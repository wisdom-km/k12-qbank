"""In-memory portal grants and personal review cards."""

from __future__ import annotations

import threading

from backend.kernel.result import StoreFault
from backend.practice.domain.student_portal import PortalGrant, ReviewCard, ReviewEvent


class MemoryStudentPortal:
    def __init__(self) -> None:
        self._grants: dict[tuple[str, str], PortalGrant] = {}
        self._cards: dict[str, ReviewCard] = {}
        self._events: dict[tuple[str, str], ReviewEvent] = {}
        self._lock = threading.Lock()

    def grant(self, student_id: str, subject_id: str) -> PortalGrant | None:
        with self._lock:
            return self._grants.get((student_id, subject_id))

    def save_grant(self, grant: PortalGrant) -> PortalGrant:
        with self._lock:
            self._grants[(grant.student_id, grant.subject_id)] = grant
            return grant

    def cards_for(self, student_id: str, subject_id: str) -> tuple[ReviewCard, ...]:
        with self._lock:
            found = [
                card
                for card in self._cards.values()
                if card.student_id == student_id and card.subject_id == subject_id
            ]
        found.sort(key=lambda card: (card.due_at, card.record_id))
        return tuple(found)

    def card(self, record_id: str) -> ReviewCard | None:
        with self._lock:
            return self._cards.get(record_id)

    def find_card(self, student_id: str, card_id: str, version_no: int) -> ReviewCard | None:
        with self._lock:
            for card in self._cards.values():
                if card.student_id == student_id and card.card_id == card_id and card.card_version_no == version_no:
                    return card
        return None

    def insert_card(self, card: ReviewCard) -> ReviewCard:
        with self._lock:
            if any(
                row.student_id == card.student_id
                and row.card_id == card.card_id
                and row.card_version_no == card.card_version_no
                for row in self._cards.values()
            ):
                raise StoreFault("duplicate")
            self._cards[card.record_id] = card
            return card

    def drop_student(self, student_id: str) -> None:
        with self._lock:
            self._grants = {key: row for key, row in self._grants.items() if key[0] != student_id}
            self._cards = {key: row for key, row in self._cards.items() if row.student_id != student_id}
            self._events = {key: row for key, row in self._events.items() if row.student_id != student_id}

    def events_for(self, record_id: str) -> tuple[ReviewEvent, ...]:
        with self._lock:
            found = [event for (key, _op), event in self._events.items() if key == record_id]
        found.sort(key=lambda event: event.created_at)
        return tuple(found)

    def apply_feedback(self, card: ReviewCard, event: ReviewEvent, expected_revision: int) -> tuple[ReviewEvent, bool]:
        with self._lock:
            existing = self._events.get((event.record_id, event.operation_key))
            if existing is not None:
                return existing, True
            current = self._cards.get(card.record_id)
            if current is None:
                raise StoreFault("not_found")
            if current.revision != expected_revision:
                raise StoreFault("conflict", {"revision": current.revision})
            self._events[(event.record_id, event.operation_key)] = event
            self._cards[card.record_id] = card
            return event, False
