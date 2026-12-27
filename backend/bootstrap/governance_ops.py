"""Admin health summary and US-12 purge. The caller owns the transaction."""

from __future__ import annotations

import json

from backend.identity.application.guard import admin_only
from backend.identity.application.notes import note, started
from backend.kernel.result import Err, Ok
from backend.practice.adapters.student_purge import purge_student_sql


def governance_summary(db: object, actor: object, loop: object) -> Ok[dict[str, object]] | Err:
    refused = admin_only(actor)
    if refused is not None:
        return refused
    students = db.students.list_all()  # type: ignore[attr-defined]
    active = sum(1 for row in students if getattr(row, "status", "") == "active")
    archived = sum(1 for row in students if getattr(row, "status", "") != "active")
    live, nbytes, archived_photos = _photos(db, loop)
    return Ok(
        {
            "migration_version": _version(db),
            "active_students": active,
            "archived_students": archived,
            "live_photos": live,
            "photo_bytes": nbytes,
            "archived_photos": archived_photos,
            "latest_audit_at": _latest_audit(db),
        }
    )


def purge_student(
    db: object,
    actor: object,
    student_id: str,
    confirm_external_id: str,
    loop: object,
    deps: object,
    request_id: str,
    freed: list[str],
) -> Ok[dict[str, object]] | Err:
    """Delete the rows. The caller removes the freed files after the transaction commits."""
    refused = admin_only(actor)
    if refused is not None:
        return refused
    student = db.students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        return Err("not_found", "not_found")
    if str(confirm_external_id) != str(getattr(student, "external_id", "")):
        return Err("validation_failed", "confirm_external_id mismatch")
    conn = getattr(db, "conn", None)
    if conn is not None:
        freed.extend(purge_student_sql(conn, student_id))
    else:
        _erase_memory(loop, db, student_id)
    note(
        deps,  # type: ignore[arg-type]
        request_id,
        started(),
        action="student_data_purged",
        actor=actor,
        target_kind="student",
        target_id=student_id,
        outcome="ok",
        detail=json.dumps({"student_id": student_id}, ensure_ascii=True),
    )
    return Ok({"purged": True, "student_id": student_id})


def forget_files(loop: object, file_ids: list[str]) -> int:
    """Remove bytes for rows that are already gone. Return how many could not be removed."""
    forget = getattr(getattr(loop, "files", None), "forget", None)
    if forget is None:
        return len(file_ids)
    left = 0
    for file_id in file_ids:
        try:
            forget(file_id)
        except OSError:
            left += 1
    return left


def _erase_memory(loop: object, db: object, student_id: str) -> None:
    papers = [
        paper
        for paper in loop.practice.list_papers()  # type: ignore[attr-defined]
        if str(getattr(paper, "student_id", "")) == student_id
    ]
    paper_ids = {str(paper.paper_id) for paper in papers}
    pages = [
        page
        for page in loop.intake.all_pages()  # type: ignore[attr-defined]
        if str(getattr(page, "paper_id", "")) in paper_ids
    ]
    intake_ids = [str(page.intake_id) for page in pages]
    file_ids = [str(getattr(page, "file_id", "") or "") for page in pages]
    drop_runs = getattr(loop.ai_runs, "drop_intakes", None)  # type: ignore[attr-defined]
    if drop_runs is not None:
        drop_runs(intake_ids)
    for paper_id in paper_ids:
        loop.items.drop_paper(paper_id)  # type: ignore[attr-defined]
        loop.decisions.drop_paper(paper_id)  # type: ignore[attr-defined]
        loop.intake.drop_paper(paper_id)  # type: ignore[attr-defined]
    file_ids.extend(loop.practice.drop_student(student_id))  # type: ignore[attr-defined]
    loop.reports.drop_student(student_id)  # type: ignore[attr-defined]
    for store_name in ("mastery", "editions", "teaching", "mistakes", "student_portal"):
        store = getattr(loop, store_name, None)
        drop_store = getattr(store, "drop_student", None)
        if drop_store is not None:
            file_ids.extend(drop_store(student_id) or ())
    shares = getattr(loop, "parent_shares", None)
    drop_shares = getattr(shares, "drop_student", None)
    if drop_shares is not None:
        drop_shares(student_id)
    for file_id in file_ids:
        if not file_id:
            continue
        if loop.practice.find_paper_by_file(file_id) is not None:  # type: ignore[attr-defined]
            continue
        if any(str(getattr(page, "file_id", "")) == file_id for page in loop.intake.all_pages()):  # type: ignore[attr-defined]
            continue
        loop.files.forget(file_id)  # type: ignore[attr-defined]
    user_id = db.links.drop_student(student_id)  # type: ignore[attr-defined]
    if user_id:
        db.sessions.drop_user(user_id)  # type: ignore[attr-defined]
        db.users.remove(user_id)  # type: ignore[attr-defined]
    db.grants.drop_student(student_id)  # type: ignore[attr-defined]
    db.subjects.drop_student(student_id)  # type: ignore[attr-defined]
    db.events.drop_student(student_id)  # type: ignore[attr-defined]
    db.students.remove(student_id)  # type: ignore[attr-defined]


def _version(db: object) -> str:
    conn = getattr(db, "conn", None)
    if conn is None:
        return "memory"
    row = conn.execute("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1").fetchone()
    return "" if row is None else str(row[0])


def _latest_audit(db: object) -> str:
    conn = getattr(db, "conn", None)
    if conn is not None:
        row = conn.execute("SELECT max(occurred_at) FROM audit_events").fetchone()
        if row is None or row[0] is None:
            return ""
        return row[0].isoformat()
    rows = getattr(getattr(db, "audits", None), "rows", ())
    if not rows:
        return ""
    latest = max(row.occurred_at for row in rows)
    return latest.isoformat()


def _photos(db: object, loop: object) -> tuple[int, int, int]:
    conn = getattr(db, "conn", None)
    if conn is not None:
        counts = conn.execute(
            """
            SELECT
                count(*) FILTER (WHERE archived_at IS NULL),
                count(*) FILTER (WHERE archived_at IS NOT NULL)
            FROM intake_page
            """
        ).fetchone()
        live = 0 if counts is None else int(counts[0])
        archived = 0 if counts is None else int(counts[1])
        rows = conn.execute("SELECT file_id FROM intake_page WHERE archived_at IS NULL").fetchall()
        total = 0
        read = getattr(getattr(loop, "files", None), "read", None)
        if read is not None:
            for row in rows:
                data = read(str(row[0]))
                if data:
                    total += len(data)
        return live, total, archived
    pages = tuple(loop.intake.all_pages())  # type: ignore[attr-defined]
    live_pages = [page for page in pages if not getattr(page, "archived_at", None)]
    archived_pages = [page for page in pages if getattr(page, "archived_at", None)]
    total = 0
    read = getattr(loop.files, "read", None)  # type: ignore[attr-defined]
    if read is not None:
        for page in live_pages:
            data = read(str(getattr(page, "file_id", "") or ""))
            if data:
                total += len(data)
    return len(live_pages), total, len(archived_pages)
