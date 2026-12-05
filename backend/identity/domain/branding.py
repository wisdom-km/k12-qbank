"""Institution brand. One database is one institution. No logo bytes here."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

DEFAULT_NAME = "番茄教育"
DEFAULT_SLOGAN = "专注精准教学与学情成长"
_NAME_MAX = 40
_SLOGAN_MAX = 80


@dataclass(frozen=True)
class InstitutionBrand:
    org_name: str
    org_slogan: str
    has_logo: bool
    logo_mime: str | None
    updated_at: datetime
    updated_by: str | None


def clean_brand_text(name: object, slogan: object) -> tuple[str, str] | None:
    """Return stripped name and slogan, or None when either side is out of range."""
    if not isinstance(name, str) or not isinstance(slogan, str):
        return None
    org_name = name.strip()
    org_slogan = slogan.strip()
    if not 1 <= len(org_name) <= _NAME_MAX:
        return None
    if len(org_slogan) > _SLOGAN_MAX:
        return None
    return org_name, org_slogan


def public_brand(row: InstitutionBrand) -> dict[str, object]:
    """Fields the login page may read. Logo bytes stay on the logo route."""
    stamp = _stamp(row.updated_at)
    logo_url = None
    if row.has_logo:
        logo_url = "/api/branding/logo?v=" + str(_version(row.updated_at))
    return {
        "org_name": row.org_name,
        "org_slogan": row.org_slogan,
        "has_logo": row.has_logo,
        "logo_url": logo_url,
        "updated_at": stamp,
    }


def _stamp(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _version(moment: datetime) -> int:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp())
