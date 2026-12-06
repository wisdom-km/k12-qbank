"""A4 fractions for a stored answer box. PDF points use a bottom-left origin."""

from __future__ import annotations

PAGE_W = 595.0
PAGE_H = 842.0


def relative_box(x: float, y: float, w: float, h: float) -> dict[str, float]:
    """Match the recognition payload: top-left fractions, rounded to 6 decimals."""
    return {
        "x": round(x / PAGE_W, 6),
        "y": round((PAGE_H - (y + h)) / PAGE_H, 6),
        "w": round(w / PAGE_W, 6),
        "h": round(h / PAGE_H, 6),
    }


def normalized_boxes(item: object) -> list[dict[str, object]]:
    """One row per stored box. An old item with no coordinates returns an empty list."""
    rows: list[dict[str, object]] = []
    for box in getattr(item, "boxes", ()) or ():
        point = relative_box(float(box.x), float(box.y), float(box.w), float(box.h))
        rows.append(
            {
                "page_no": int(box.page_no),
                "box_no": int(box.box_no),
                "x": point["x"],
                "y": point["y"],
                "w": point["w"],
                "h": point["h"],
                "kind": str(getattr(box, "kind", "") or ""),
            }
        )
    return rows
