"""Readable paper titles. The caller supplies the frozen snapshot strings."""

from __future__ import annotations

SUBJECT_LABELS = {
    "math": "数学",
    "chinese": "语文",
    "english": "英语",
    "physics": "物理",
    "chemistry": "化学",
    "biology": "生物",
    "geography": "地理",
}


def day_stamp(issued_on: str) -> str:
    text = issued_on.strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[5:10]
    return text


def plain_title(label: str, issued_on: str) -> str:
    text = label.strip() or "纸卷"
    return f"{text} · {day_stamp(issued_on)}"


def follow_title(issued_on: str) -> str:
    return f"错题再练 · {day_stamp(issued_on)}"


def subject_label(subject_id: str) -> str:
    return SUBJECT_LABELS.get(subject_id, subject_id or "纸卷")


def lesson_or_subject(subject_id: str, snapshot: object | None, books: object | None) -> str:
    fallback = subject_label(subject_id)
    if snapshot is None or books is None:
        return fallback
    book_id = str(getattr(snapshot, "book_id", "") or "")
    page = getattr(snapshot, "pdf_page", None)
    if not book_id or page is None:
        return fallback
    try:
        page_no = int(page)
    except (TypeError, ValueError):
        return fallback
    for lesson in books.lessons_of(book_id):  # type: ignore[attr-defined]
        start = int(getattr(lesson, "start_page", 0))
        end = int(getattr(lesson, "end_page", 0))
        if start <= page_no <= end:
            title = str(getattr(lesson, "lesson_title", "") or "").strip()
            return title or fallback
    return fallback


def face_kwargs(face: dict[str, str] | None) -> dict[str, str]:
    raw = face or {}
    return {
        "paper_title": str(raw.get("paper_title") or ""),
        "batch_id": str(raw.get("batch_id") or ""),
        "grade_snapshot": str(raw.get("grade_snapshot") or ""),
        "term_key": str(raw.get("term_key") or ""),
        "class_name_snapshot": str(raw.get("class_name_snapshot") or ""),
        "heading": str(raw.get("heading") or ""),
    }
