"""Plain records. No hashing and no database types."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class User:
    user_id: str
    username: str
    role: str
    status: str
    password_hash: str
    password_algo: str
    created_at: datetime
    updated_at: datetime
    disabled_at: datetime | None = None
    must_change_password: bool = False
    student_roster_scope: str = "none"
    can_view_all_subjects: bool = False


@dataclass(frozen=True)
class Student:
    student_id: str
    external_id: str
    name: str
    grade: str
    subject_id: str
    status: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    class_name: str = ""
    entry_grade_code: int | None = None
    entry_academic_year: int | None = None
    enrolled_on: date | None = None
    grade_offset: int = 0
    auto_promote: bool = True


@dataclass(frozen=True)
class Session:
    session_id: str
    user_id: str
    csrf_token: str
    issued_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    user_agent_hash: str = ""
    ip_hash: str = ""


@dataclass(frozen=True)
class Grant:
    grant_id: str
    teacher_id: str
    student_id: str
    subject_id: str
    granted_by: str
    granted_at: datetime
    revoked_at: datetime | None = None


@dataclass(frozen=True)
class EnrollmentEvent:
    event_id: str
    student_id: str
    event_type: str
    occurred_at: datetime
    grade_label: str = ""
    class_name: str = ""
    grade_offset: int = 0
    actor_user_id: str = ""
    note: str = ""


@dataclass(frozen=True)
class AuditRecord:
    occurred_at: datetime
    request_id: str
    actor_user_id: str
    actor_role: str
    action: str
    target_kind: str
    target_id: str
    reason_code: str
    outcome: str
    detail_json: str = ""
