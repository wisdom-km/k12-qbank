"""Parent share links. Plaintext tokens stay in the create result only."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from backend.kernel.result import Err, Ok
from backend.practice.application.growth_archive import term_label
from backend.practice.application.analytics_dict import RECHECK_NOTICE
from backend.practice.application.learning_report import SUBJECTS
from backend.practice.application.student_history import _can_write_subject
from backend.practice.domain.parent_share import (
    ParentShare,
    hash_passcode,
    hash_token,
    link_state,
    lock_minutes,
    new_passcode,
    new_share_id,
    new_token,
    passcode_matches,
    status_label,
)

_DENIED = "没有该学科的写权限"
_LOCKED = "访问码已锁定，请 15 分钟后再试"
_UNAVAILABLE = "这份链接已失效"
_REJECTED = "访问码不正确"
_MISSING = "链接不存在"


def create_link(
    actor: object,
    student_id: str,
    payload: object,
    grants: object,
    store: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    if not isinstance(payload, dict):
        return Err("validation_failed", "validation_failed")
    subject_id = str(payload.get("subject_id") or "").strip()
    scope = str(payload.get("scope") or "").strip()
    if not subject_id or scope not in {"term", "all"}:
        return Err("validation_failed", "validation_failed")
    days = payload.get("expires_days", 7)
    if isinstance(days, bool) or days not in (7, 30):
        return Err("validation_failed", "有效期只支持 7 天或 30 天")
    include_name = payload.get("include_name", False)
    if not isinstance(include_name, bool):
        return Err("validation_failed", "validation_failed")
    refused = _guard(actor, grants, student_id, subject_id)
    if refused is not None:
        return refused
    term_key = "" if scope == "all" else str(payload.get("term_key") or "")
    token = new_token()
    code = new_passcode()
    row = ParentShare(
        share_id=new_share_id(),
        token_hash=hash_token(token),
        passcode_hash=hash_passcode(code),
        student_id=student_id,
        subject_id=subject_id,
        scope=scope,
        term_key=term_key,
        include_name=include_name,
        created_by=str(getattr(actor, "user_id", "") or ""),
        created_at=now,
        expires_at=now + timedelta(days=int(days)),
        revoked_at=None,
        failed_attempts=0,
        locked_until=None,
        last_viewed_at=None,
        view_count=0,
    )
    store.add(row)  # type: ignore[attr-defined]
    return Ok(
        {
            "share_id": row.share_id,
            "share_url": "/share/" + token,
            "passcode": code,
            "expires_at": row.expires_at.isoformat(),
            "include_name": include_name,
            "scope": scope,
            "term_key": term_key,
            "expires_days": int(days),
            "subject_id": subject_id,
        }
    )


def list_links(
    actor: object,
    student_id: str,
    subject_id: str,
    grants: object,
    store: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    subject = subject_id.strip()
    if not subject:
        return Err("validation_failed", "validation_failed")
    refused = _guard(actor, grants, student_id, subject)
    if refused is not None:
        return refused
    rows = [
        _public_row(row, now)
        for row in store.list_student(student_id, subject)  # type: ignore[attr-defined]
    ]
    return Ok({"shares": rows})


def revoke_link(
    actor: object,
    share_id: str,
    grants: object,
    store: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    row = store.find_id(share_id)  # type: ignore[attr-defined]
    if row is None:
        return Err("not_found", _MISSING)
    refused = _guard(actor, grants, row.student_id, row.subject_id)
    if refused is not None:
        return refused

    def close(current: ParentShare | None) -> tuple[ParentShare | None, bool]:
        if current is None or current.revoked_at is not None:
            return None, False
        return replace(current, revoked_at=now), True

    changed = store.change(share_id, close)  # type: ignore[attr-defined]
    return Ok(
        {
            "revoked": True,
            "changed": changed,
            "share_id": row.share_id,
            "student_id": row.student_id,
            "subject_id": row.subject_id,
        }
    )


def describe_link(store: object, token: str, now: datetime) -> dict[str, object]:
    row = store.find_token(hash_token(token))  # type: ignore[attr-defined]
    if row is None:
        return {"status": "not_found", "needs_passcode": False}
    state = link_state(row, now)
    return {"status": state, "needs_passcode": state == "valid"}


def unlock_link(store: object, token: str, passcode: object, now: datetime) -> Ok[dict[str, object]] | Err:
    code = passcode if isinstance(passcode, str) else ""
    code = code.strip()
    if len(code) != 4 or not code.isdigit():
        return Err("validation_failed", "请输入 4 位数字访问码")
    found = store.find_token(hash_token(token))  # type: ignore[attr-defined]
    if found is None:
        return Err("not_found", _MISSING)
    # The count and the revocation are read under the lock, so guesses cannot share one count.
    return store.change(found.share_id, lambda row: _attempt(row, code, now))  # type: ignore[attr-defined]


def _attempt(
    row: ParentShare | None,
    code: str,
    now: datetime,
) -> tuple[ParentShare | None, Ok[dict[str, object]] | Err]:
    if row is None:
        return None, Err("not_found", _MISSING)
    state = link_state(row, now)
    if state in {"expired", "revoked"}:
        return None, Err("share_unavailable", _UNAVAILABLE)
    if state == "locked":
        return None, Err("share_locked", _LOCKED)
    if not passcode_matches(row.passcode_hash, code):
        base = row.failed_attempts
        if row.locked_until is not None and row.locked_until <= now:
            base = 0
        attempts = base + 1
        locked = now + timedelta(minutes=lock_minutes()) if attempts >= 5 else None
        refused = Err("share_locked", _LOCKED) if attempts >= 5 else Err("passcode_rejected", _REJECTED)
        return replace(row, failed_attempts=attempts, locked_until=locked), refused
    opened = {
        "student_id": row.student_id,
        "subject_id": row.subject_id,
        "scope": row.scope,
        "term_key": row.term_key,
        "include_name": row.include_name,
    }
    seen = replace(row, failed_attempts=0, locked_until=None, view_count=row.view_count + 1, last_viewed_at=now)
    return seen, Ok(opened)


def parent_document(flags: dict[str, object], report: dict[str, object], brand: dict[str, object]) -> dict[str, object]:
    student = report.get("student") if isinstance(report.get("student"), dict) else {}
    include = bool(flags.get("include_name"))
    grade = str(student.get("grade") or "")
    room = str(student.get("class_name") or "")
    place = " ".join(part for part in (grade, room) if part)
    external = str(student.get("external_id") or "")
    if include:
        label = " ".join(part for part in (str(student.get("name") or ""), place) if part)
    else:
        label = " ".join(part for part in (("学号 " + external).strip(), place) if part)
    subject_id = str(report.get("subject_id") or flags.get("subject_id") or "")
    names = {code: label_text for code, label_text in SUBJECTS}
    scope = str(flags.get("scope") or report.get("scope") or "term")
    term = "" if scope == "all" else str(flags.get("term_key") or report.get("term_key") or "")
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    review = report.get("review") if isinstance(report.get("review"), dict) else {}
    document: dict[str, object] = {
        "brand": {
            "org_name": brand.get("org_name"),
            "org_slogan": brand.get("org_slogan"),
            "logo_url": brand.get("logo_url"),
        },
        "student_label": label,
        "subject_name": names.get(subject_id, subject_id),
        "period_label": term_label(term),
        "summary": {
            "confirmed_items": summary.get("confirmed_items"),
            "avg_paper_rate": summary.get("avg_paper_rate"),
            "delta": summary.get("delta"),
        },
        "trajectory": _trend(report.get("trajectory")),
        "abilities": _abilities(report.get("abilities")),
        "review": {
            "teacher_rating": review.get("teacher_rating"),
            "strengths": str(review.get("strengths") or ""),
            "weaknesses": str(review.get("weaknesses") or ""),
            "suggestions": str(review.get("suggestions") or ""),
        },
        "weak_points": _weak(report.get("weak_points")),
        "prerequisites": _prior(report.get("prerequisites")),
    }
    recheck = 0
    raw_recheck = summary.get("recheck_paper_count") if isinstance(summary, dict) else 0
    if isinstance(raw_recheck, int) and not isinstance(raw_recheck, bool):
        recheck = raw_recheck
    if recheck > 0:
        document["recheck_notice"] = RECHECK_NOTICE
    if include:
        document["name"] = str(student.get("name") or "")
    return document


def _guard(actor: object, grants: object, student_id: str, subject_id: str) -> Err | None:
    if _can_write_subject(actor, grants, student_id, subject_id):
        return None
    return Err("permission_denied", _DENIED)


def _public_row(row: ParentShare, now: datetime) -> dict[str, object]:
    state = link_state(row, now)
    return {
        "share_id": row.share_id,
        "scope": row.scope,
        "term_key": row.term_key,
        "include_name": row.include_name,
        "created_at": row.created_at.isoformat(),
        "expires_at": row.expires_at.isoformat(),
        "revoked_at": None if row.revoked_at is None else row.revoked_at.isoformat(),
        "view_count": row.view_count,
        "status": status_label(state),
    }


def _trend(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    rows = []
    for item in value:
        if not isinstance(item, dict):
            continue
        rows.append(
            {
                "title": str(item.get("title") or ""),
                "date": str(item.get("date") or ""),
                "pct_score": item.get("pct_score"),
                "source": str(item.get("source") or ""),
            }
        )
    return rows


def _abilities(value: object) -> list[dict[str, object]]:
    dimensions = value.get("dimensions") if isinstance(value, dict) else None
    if not isinstance(dimensions, list):
        return []
    rows = []
    for item in dimensions:
        if not isinstance(item, dict):
            continue
        rows.append(
            {
                "key": item.get("key"),
                "label": item.get("label"),
                "score": item.get("score"),
                "sample_count": item.get("sample_count"),
                "evidence_status": item.get("evidence_status"),
            }
        )
    return rows


def _weak(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    rows = []
    for item in value:
        if not isinstance(item, dict):
            continue
        rows.append({"name": item.get("name"), "misses": item.get("misses")})
    return rows


def _prior(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    rows = []
    for item in value:
        if not isinstance(item, dict):
            continue
        rows.append(
            {
                "point_name": item.get("point_name"),
                "prerequisite_name": item.get("prerequisite_name"),
                "mastery": item.get("mastery"),
                "hint": item.get("hint"),
            }
        )
    return rows
