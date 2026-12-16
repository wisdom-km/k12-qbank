"""One login bound to one stable student id. A unique username is not a binding."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class StudentAccountLink:
    student_id: str
    user_id: str
    status: str
    created_by: str
    created_at: datetime
    updated_at: datetime | None = None
