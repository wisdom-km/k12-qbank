"""The one place that says who may open a paper or read a student's work.

Having issued a paper is not enough: a revoked grant closes it. An administrator may open everything.
"""

from __future__ import annotations


def may_read_student(auth: object, role: str, actor_id: str, student_id: str, subject_id: str) -> bool:
    if role == "admin":
        return True
    if role != "teacher":
        return False
    return bool(auth.allow(actor_id, student_id, subject_id))  # type: ignore[attr-defined]


def granted_pairs(grants: object, teacher_id: str) -> set[tuple[str, str]]:
    """Every student and subject this teacher holds right now. The same rule as allow(), read once for a list."""
    return {
        (str(row.student_id), str(row.subject_id))
        for row in grants.list_all()  # type: ignore[attr-defined]
        if row.teacher_id == teacher_id and row.revoked_at is None
    }


def may_open_paper(auth: object, role: str, actor_id: str, paper: object) -> bool:
    if role == "admin":
        return True
    if role != "teacher" or str(getattr(paper, "teacher_id", "") or "") != actor_id:
        return False
    return may_read_student(auth, role, actor_id, str(getattr(paper, "student_id")), str(getattr(paper, "subject_id")))
