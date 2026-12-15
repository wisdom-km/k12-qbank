"""One frozen report edition. The snapshot is not rewritten."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ReportEdition:
    publication_id: str
    student_id: str
    subject_id: str
    period_kind: str
    period_key: str
    edition_no: int
    status: str
    supersedes_publication_id: str
    evidence_digest: str
    metrics_version: str
    snapshot: dict[str, object]
    pause_reason: str
    published_by: str
    published_at: datetime
    paused_at: datetime | None
