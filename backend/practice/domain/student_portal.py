"""Portal switches and the recall ladder. Feedback never writes mastery."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

RATINGS = frozenset({"forgot", "hard", "remembered", "easy", "skip"})
SOURCES = frozenset({"teacher_task", "mistake", "self_study"})
STATES = frozenset({"active", "stable", "paused"})
_LADDER = (0, 1, 3, 7, 14, 30, 60, 120)
_STABLE_AFTER = 3
_PRIVATE_SECTIONS = frozenset({"教师笔记", "teacher_note"})


@dataclass(frozen=True)
class PortalGrant:
    student_id: str
    subject_id: str
    allow_mistakes: bool = True
    allow_mistake_answers: bool = False
    allow_mistake_images: bool = False
    allow_reports: bool = True
    allow_boards: bool = False
    daily_card_limit: int = 10
    daily_minutes_target: int = 20
    updated_by: str = ""
    updated_at: datetime | None = None


@dataclass(frozen=True)
class ReviewCard:
    record_id: str
    student_id: str
    subject_id: str
    card_id: str
    card_version_no: int
    source_kind: str
    state: str
    interval_days: int
    consecutive_easy: int
    due_at: datetime
    last_reviewed_at: datetime | None
    revision: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ReviewEvent:
    event_id: str
    record_id: str
    student_id: str
    operation_key: str
    rating: str
    prev_interval_days: int
    next_interval_days: int
    result_state: str
    result_revision: int
    result_due_at: datetime
    created_at: datetime


@dataclass(frozen=True)
class FeedbackResult:
    record_id: str
    operation_key: str
    rating: str
    interval_days: int
    revision: int
    state: str
    due_at: datetime
    idempotent: bool


def default_grant(student_id: str, subject_id: str) -> PortalGrant:
    return PortalGrant(student_id=student_id, subject_id=subject_id)


def grant_ok(limit: int, minutes: int) -> bool:
    return 1 <= limit <= 100 and 5 <= minutes <= 180


def public_sections(sections: tuple[tuple[str, str], ...]) -> tuple[dict[str, str], ...]:
    kept = [
        {"heading": heading, "body": body}
        for heading, body in sections
        if heading not in _PRIVATE_SECTIONS
    ]
    return tuple(kept)


def apply_rating(card: ReviewCard, rating: str, now: datetime) -> ReviewCard:
    """Move one card. Skip only postpones. Easy can leave the daily queue."""
    interval = card.interval_days
    easy = card.consecutive_easy
    state = card.state
    if rating == "forgot":
        interval, easy, state = 0, 0, "active"
    elif rating == "hard":
        interval, easy, state = _drop(interval), 0, "active"
    elif rating == "remembered":
        interval, easy, state = _climb(interval, 1), 0, "active"
    elif rating == "easy":
        easy += 1
        interval = _climb(interval, easy)
        state = "stable" if easy >= _STABLE_AFTER else "active"
    due = card.due_at
    if rating == "skip":
        base = card.due_at if card.due_at > now else now
        due = base + timedelta(days=1)
    else:
        due = now + timedelta(days=interval)
    return replace(
        card,
        interval_days=interval,
        consecutive_easy=easy,
        state=state,
        due_at=due,
        last_reviewed_at=now,
        revision=card.revision + 1,
        updated_at=now,
    )


def due_slice(cards: tuple[ReviewCard, ...], now: datetime, limit: int) -> tuple[tuple[ReviewCard, ...], int]:
    """Show at most `limit` due cards, spread across the overdue pile."""
    due = tuple(
        sorted(
            (card for card in cards if card.state == "active" and card.due_at <= now),
            key=lambda card: (card.due_at, card.record_id),
        )
    )
    shown = _spread(due, limit)
    return shown, len(due) - len(shown)


def card_public(card: ReviewCard) -> dict[str, object]:
    return {
        "record_id": card.record_id,
        "card_id": card.card_id,
        "card_version_no": card.card_version_no,
        "source_kind": card.source_kind,
        "state": card.state,
        "interval_days": card.interval_days,
        "consecutive_easy": card.consecutive_easy,
        "due_at": card.due_at.isoformat(),
        "revision": card.revision,
    }


def _spread(cards: tuple[ReviewCard, ...], limit: int) -> tuple[ReviewCard, ...]:
    if limit <= 0 or not cards:
        return ()
    if len(cards) <= limit:
        return cards
    if limit == 1:
        return (cards[0],)
    last = len(cards) - 1
    picked: list[int] = []
    for step in range(limit):
        index = round(step * last / (limit - 1))
        if index not in picked:
            picked.append(index)
    cursor = 0
    while len(picked) < limit and cursor < len(cards):
        if cursor not in picked:
            picked.append(cursor)
        cursor += 1
    picked.sort()
    return tuple(cards[index] for index in picked)


def _index(days: int) -> int:
    found = 0
    for index, step in enumerate(_LADDER):
        if step <= days:
            found = index
    return found


def _climb(days: int, steps: int) -> int:
    index = min(len(_LADDER) - 1, _index(days) + max(steps, 0))
    return _LADDER[index]


def _drop(days: int) -> int:
    index = _index(days)
    if index == 0:
        return 0
    return _LADDER[index - 1]
