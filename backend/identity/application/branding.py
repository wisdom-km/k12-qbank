"""Brand reads and writes for HTTP. Logo bytes are not part of the public dict."""

from __future__ import annotations

from datetime import datetime

from backend.identity.domain.branding import clean_brand_text, public_brand
from backend.identity.domain.logo_bytes import sniff_logo


def brand_json(store: object) -> dict[str, object]:
    return public_brand(store.read())  # type: ignore[attr-defined]


def save_brand_text(store: object, payload: object, actor_id: str, moment: datetime) -> dict[str, object] | None:
    if not isinstance(payload, dict):
        return None
    cleaned = clean_brand_text(payload.get("org_name"), payload.get("org_slogan"))
    if cleaned is None:
        return None
    org_name, org_slogan = cleaned
    row = store.save_text(org_name, org_slogan, actor_id, moment)  # type: ignore[attr-defined]
    return public_brand(row)


def save_brand_logo(
    store: object,
    data: bytes,
    declared: str,
    actor_id: str,
    moment: datetime,
) -> dict[str, object] | None:
    mime = sniff_logo(data, declared)
    if mime is None:
        return None
    row = store.save_logo(data, mime, actor_id, moment)  # type: ignore[attr-defined]
    return public_brand(row)


def clear_brand_logo(store: object, actor_id: str, moment: datetime) -> dict[str, object]:
    row = store.clear_logo(actor_id, moment)  # type: ignore[attr-defined]
    return public_brand(row)


def brand_logo(store: object) -> tuple[bytes, str] | None:
    return store.logo()  # type: ignore[attr-defined]
