"""Pair an answer with the one lesson named in the sidecar.

Hand-written pairs stay in import_book. This module runs only when an answer
missed every hand pair. A title that matches more than one lesson is refused.
"""

from __future__ import annotations

import re

from backend.catalog.domain.answer import AnswerDraft
from backend.catalog.domain.book_lesson import BookLesson, fold_title

_PREFIX = re.compile(r"^(?:第\d+课时|课时\d+|\d+\.\d+|\d+[、.])")
HandPair = tuple[int, int, tuple[str, ...] | None]


def lessons_from_meta(raw: object) -> tuple[dict[str, str], str]:
    """Return answer key to lesson title, and a page reason when the shape is illegal."""
    if raw is None:
        return {}, ""
    if not isinstance(raw, dict):
        return {}, "unknown_field"
    answers = raw.get("answers")
    if not isinstance(answers, list):
        return {}, "not_draft"
    found: dict[str, str] = {}
    for item in answers:
        if not isinstance(item, dict):
            return {}, "not_draft"
        key = item.get("key")
        title = item.get("lesson_title")
        if not isinstance(key, str) or not isinstance(title, str):
            return {}, "not_draft"
        found[key] = title.strip()
    return found, ""


def assign_answers(
    answer_page: int,
    answers: list[AnswerDraft],
    answer_lessons: dict[str, str],
    pairs: tuple[HandPair, ...],
    lessons: tuple[BookLesson, ...],
    questions_on: dict[int, set[str]],
) -> tuple[dict[str, int], dict[str, str], int]:
    """Return linked keys, refused keys, and how many answers were paired by lesson."""
    linked: dict[str, int] = {}
    failed: dict[str, str] = {}
    auto_paired = 0
    for answer in answers:
        targets = [
            question_page
            for page_no, question_page, keys in pairs
            if page_no == answer_page and (keys is None or answer.question_key in keys)
        ]
        unique = set(targets)
        if len(unique) > 1:
            failed[answer.key] = "pairing_overlap"
            continue
        if len(unique) == 1:
            target = targets[0]
            if answer.question_key not in questions_on.get(target, set()):
                failed[answer.key] = "no_question"
            else:
                linked[answer.key] = target
            continue
        page_no, reason, counted = pair_by_lesson(
            answer.key,
            answer.question_key,
            answer_lessons,
            lessons,
            questions_on,
        )
        if counted and page_no is not None:
            linked[answer.key] = page_no
            auto_paired += 1
        else:
            failed[answer.key] = reason
    return linked, failed, auto_paired


def pair_by_lesson(
    answer_key: str,
    question_key: str,
    answer_lessons: dict[str, str],
    lessons: tuple[BookLesson, ...],
    questions_on: dict[int, set[str]],
) -> tuple[int | None, str, bool]:
    """Return the question page, a refusal reason, and whether this row counts as auto."""
    if not lessons:
        return None, "unpaired_answer", False
    wanted = answer_lessons.get(answer_key, "")
    if not isinstance(wanted, str) or not wanted.strip():
        return None, "unpaired_answer", False
    matched = match_lessons(wanted, lessons)
    if len(matched) > 1:
        return None, "ambiguous_lesson_pair", False
    if len(matched) == 0:
        return None, "unpaired_answer", False
    lesson = matched[0]
    found = [
        number
        for number, keys in questions_on.items()
        if lesson.start_page <= number <= lesson.end_page and question_key in keys
    ]
    if len(found) > 1:
        return None, "pairing_overlap", False
    if len(found) == 0:
        return None, "no_question", False
    return found[0], "", True


def match_lessons(wanted: str, lessons: tuple[BookLesson, ...]) -> tuple[BookLesson, ...]:
    """Exact folded titles win. A leading ordinal is stripped only when nothing matches."""
    folded = fold_title(wanted.strip())
    exact = [lesson for lesson in lessons if fold_title(lesson.lesson_title) == folded]
    if exact:
        return _unique(exact)
    wanted_core = _core(folded)
    if not wanted_core:
        return ()
    hits: list[BookLesson] = []
    for lesson in lessons:
        lesson_fold = fold_title(lesson.lesson_title)
        lesson_core = _core(lesson_fold)
        if wanted_core != folded:
            if lesson_fold == wanted_core or lesson_core == wanted_core:
                hits.append(lesson)
        elif lesson_core != lesson_fold and lesson_core == folded:
            hits.append(lesson)
    return _unique(hits)


def _core(folded: str) -> str:
    return _PREFIX.sub("", folded, count=1)


def _unique(lessons: list[BookLesson]) -> tuple[BookLesson, ...]:
    chosen: list[BookLesson] = []
    for lesson in lessons:
        if any(_same_lesson(lesson, item) for item in chosen):
            continue
        chosen.append(lesson)
    return tuple(chosen)


def _same_lesson(left: BookLesson, right: BookLesson) -> bool:
    return (
        left.start_page == right.start_page
        and left.end_page == right.end_page
        and left.lesson_order == right.lesson_order
        and fold_title(left.lesson_title) == fold_title(right.lesson_title)
    )
