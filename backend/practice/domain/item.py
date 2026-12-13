"""One frozen row of a multi-item practice. Score stays empty without an institution rule."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class PracticeItem:
    """order_no is the frozen sequence. The paper row still keeps its own compatibility ids.

    page_no, slot_no, and slot_span are the issue-time slot. Old rows default to 1.
    option_text is the frozen choice lines. A later catalog edit does not change them.
    """

    paper_id: str
    order_no: int
    question_version_id: str
    answer_version_id: str
    score: int | None = None
    stem_text: str = ""
    answer_text: str = ""
    page_no: int = 1
    slot_no: int = 1
    slot_span: int = 1
    option_text: str = ""
    placed_lines: tuple[tuple[str, float, float], ...] = ()
    boxes: tuple[ItemBox, ...] = ()
    stem_parts: tuple[tuple[str, str], ...] | None = None
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None = None
    formula_draw: tuple[tuple[object, ...], ...] | None = None


@dataclass(frozen=True)
class ItemBox:
    """One answer box stored at issue time. Coordinates are PDF points."""

    box_no: int
    page_no: int
    x: float
    y: float
    w: float
    h: float
    kind: str


def stored_item(paper_id: str, item: PracticeItem) -> PracticeItem:
    """Copy every frozen field onto this paper. New fields must not be dropped."""
    return replace(item, paper_id=paper_id)


def dependent_pages(item: PracticeItem) -> tuple[int, ...] | None:
    """Pages this item depends on. None means the stored page mapping is not usable."""
    if item.page_no < 1 or item.slot_span < 1:
        return None
    pages = set(range(item.page_no, item.page_no + item.slot_span))
    for box in item.boxes:
        if box.page_no < 1:
            return None
        pages.add(box.page_no)
    return tuple(sorted(pages))


def recheck_targets(items: tuple[PracticeItem, ...] | list[PracticeItem], page_no: int) -> tuple[str, tuple[int, ...]]:
    """Affected order numbers after one page is replaced.

    An empty reason means the mapping is reliable. page_mapping_uncertain means
    every current conclusion on the paper must be marked, not only these orders.
    """
    if not items:
        return "page_mapping_uncertain", ()
    orders: list[int] = []
    for item in items:
        pages = dependent_pages(item)
        if pages is None:
            return "page_mapping_uncertain", tuple(sorted(row.order_no for row in items))
        if page_no in pages:
            orders.append(item.order_no)
    return "", tuple(sorted(orders))


class PaperEmpty(Exception):
    """The paper is missing, or it has no question version to fall back to."""

    def __init__(self, paper_id: str) -> None:
        self.paper_id = paper_id
        super().__init__(paper_id)
