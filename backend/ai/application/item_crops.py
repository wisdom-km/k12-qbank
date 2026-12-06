"""Check optional per-item JPEG crops. Bytes stay in memory and are not logged."""

from __future__ import annotations

import base64
import json

_JPEG = b"\xff\xd8\xff"
_PER_CROP = 180_000
_TOTAL = 600_000
_MAX_ITEMS = 40


def parse_item_crops(
    raw: bytes,
    allowed: set[int] | None,
    intake_cap: int,
) -> tuple[dict[int, bytes] | None, str]:
    """Return decoded crops, or an error code. Missing crops stay on the whole-page path."""
    if not raw or not raw.strip():
        return None, ""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None, "validation_failed"
    if not isinstance(payload, dict):
        return None, "validation_failed"
    if "item_crops" not in payload:
        return None, ""
    crops = payload.get("item_crops")
    if crops is None or crops == {}:
        return None, ""
    if not isinstance(crops, dict):
        return None, "item_crops_invalid"
    if len(crops) > _MAX_ITEMS:
        return None, "payload_too_large"
    total_cap = _TOTAL if intake_cap < 1 else min(_TOTAL, intake_cap)
    decoded: dict[int, bytes] = {}
    total = 0
    for key, value in crops.items():
        order = _order(key)
        if order is None:
            return None, "item_crops_invalid"
        if allowed is not None and order not in allowed:
            return None, "item_crops_invalid"
        blob = _jpeg(value)
        if blob is None:
            return None, "item_crops_invalid"
        if len(blob) > _PER_CROP or len(blob) > total_cap:
            return None, "payload_too_large"
        total += len(blob)
        if total > total_cap:
            return None, "payload_too_large"
        decoded[order] = blob
    return decoded, ""


def orders_on_page(stores: object, intake_id: str) -> set[int] | None:
    """Item numbers on this intake page. None when the page itself is missing."""
    page = getattr(stores, "intake").get(intake_id)
    if page is None:
        return None
    page_no = int(page.page_no)
    orders: set[int] = set()
    for item in getattr(stores, "items").items_of(page.paper_id):
        boxes = getattr(item, "boxes", ()) or ()
        on_page = int(getattr(item, "page_no", 0) or 0) == page_no
        if not on_page:
            on_page = any(int(getattr(box, "page_no", 0) or 0) == page_no for box in boxes)
        if on_page:
            orders.add(int(item.order_no))
    return orders


def _order(key: object) -> int | None:
    if isinstance(key, bool) or not isinstance(key, str) or not key.isdigit():
        return None
    order = int(key)
    if order < 1:
        return None
    return order


def _jpeg(value: object) -> bytes | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        blob = base64.b64decode(value, validate=True)
    except Exception:
        return None
    if not blob.startswith(_JPEG):
        return None
    return blob
