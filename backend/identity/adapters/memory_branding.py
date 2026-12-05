"""In-memory institution brand. The default row matches V023."""

from __future__ import annotations

import threading
from datetime import datetime, timezone

from backend.identity.domain.branding import DEFAULT_NAME, DEFAULT_SLOGAN, InstitutionBrand


class MemoryBranding:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._name = DEFAULT_NAME
        self._slogan = DEFAULT_SLOGAN
        self._logo: bytes | None = None
        self._mime: str | None = None
        self._updated_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self._updated_by: str | None = None

    def read(self) -> InstitutionBrand:
        with self._lock:
            return self._row()

    def save_text(self, org_name: str, org_slogan: str, actor_id: str, moment: datetime) -> InstitutionBrand:
        with self._lock:
            self._name = org_name
            self._slogan = org_slogan
            self._touch(actor_id, moment)
            return self._row()

    def save_logo(self, data: bytes, mime: str, actor_id: str, moment: datetime) -> InstitutionBrand:
        with self._lock:
            self._logo = bytes(data)
            self._mime = mime
            self._touch(actor_id, moment)
            return self._row()

    def clear_logo(self, actor_id: str, moment: datetime) -> InstitutionBrand:
        with self._lock:
            self._logo = None
            self._mime = None
            self._touch(actor_id, moment)
            return self._row()

    def logo(self) -> tuple[bytes, str] | None:
        with self._lock:
            if self._logo is None or self._mime is None:
                return None
            return self._logo, self._mime

    def _touch(self, actor_id: str, moment: datetime) -> None:
        self._updated_by = actor_id
        self._updated_at = moment

    def _row(self) -> InstitutionBrand:
        return InstitutionBrand(
            org_name=self._name,
            org_slogan=self._slogan,
            has_logo=self._logo is not None and self._mime is not None,
            logo_mime=self._mime,
            updated_at=self._updated_at,
            updated_by=self._updated_by,
        )
