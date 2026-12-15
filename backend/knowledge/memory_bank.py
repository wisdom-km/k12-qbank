"""In-memory textbook tree, cards, and knowledge packs."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

from backend.knowledge.models import (
    POINT_STATUSES,
    CardVersion,
    KnowledgeCard,
    KnowledgeFault,
    KnowledgePoint,
    Method,
    TextbookNode,
)
from backend.knowledge.pack_io import Snap, build_zip, inspect_pack
from backend.knowledge.pack_plan import (
    CardWrite,
    MethodWrite,
    NodeWrite,
    PointWrite,
    TagWrite,
    applied_body,
    binding_matches,
    card_row,
    lesson_rows,
    method_row,
    node_row,
    plan_writes,
    point_row,
    publish_matches,
    require_binding,
    tag_rows,
)
from backend.knowledge.rules import (
    assert_node_graph,
    can_publish_card,
    can_revise_card,
    can_see_card,
    checked_card_type,
    checked_confidence,
    checked_crop_file_id,
    filter_cards,
    initial_card_status,
    merged_point,
    review_items,
)


class MemoryKnowledgeBank:
    def __init__(self, points: object, methods: object, tagger: object) -> None:
        self._points = points
        self._methods = methods
        self._tagger = tagger
        self._nodes: dict[str, TextbookNode] = {}
        self._lessons: dict[str, tuple[str, ...]] = {}
        self._cards: dict[str, KnowledgeCard] = {}
        self._versions: dict[str, tuple[CardVersion, ...]] = {}
        self._applied: dict[tuple[str, str], tuple[str, str]] = {}

    def retire_point(self, point_id: str, role: str) -> KnowledgePoint:
        _admin(role)
        point = self._need_point(point_id)
        stored = replace(point, status="retired")
        self._points.replace_point(stored)  # type: ignore[attr-defined]
        return stored

    def merge_point(self, point_id: str, target_id: str, role: str) -> KnowledgePoint:
        _admin(role)
        source = self._need_point(point_id)
        target = self._points.by_id(target_id)  # type: ignore[attr-defined]
        if target is None:
            raise KnowledgeFault("not_found")
        stored = merged_point(source, target)
        self._points.replace_point(stored)  # type: ignore[attr-defined]
        return stored

    def impact(self, point_id: str) -> dict[str, object]:
        self._need_point(point_id)
        points = self._points.list_points()  # type: ignore[attr-defined]
        return {
            "point_id": point_id,
            "question_count": len(self._tagger.versions_for_point(point_id)),  # type: ignore[attr-defined]
            "textbook_lesson_count": sum(1 for ids in self._lessons.values() if point_id in ids),
            "card_count": sum(1 for card in self._cards.values() if point_id in card.point_ids),
            "child_point_count": sum(1 for row in points if row.parent_id == point_id),
            "dependent_point_count": sum(1 for row in points if point_id in row.prerequisite_ids),
        }

    def peer_point_ids(self, point_id: str) -> tuple[str, ...]:
        found: list[str] = []
        for ids in self._lessons.values():
            if point_id not in ids:
                continue
            for other in ids:
                if other != point_id and other not in found:
                    found.append(other)
        return tuple(found)

    def point_of(self, point_id: str) -> KnowledgePoint | None:
        return self._points.by_id(point_id)  # type: ignore[attr-defined]

    def method_of(self, method_id: str) -> Method | None:
        return self._methods.by_id(method_id)  # type: ignore[attr-defined]

    def delete_point(self, point_id: str, role: str) -> None:
        _admin(role)
        self._need_point(point_id)
        if self._point_held(point_id):
            raise KnowledgeFault("referenced")
        self._points.remove(point_id)  # type: ignore[attr-defined]

    def create_method(self, method: Method, role: str) -> Method:
        _admin(role)
        self._methods.insert(method)  # type: ignore[attr-defined]
        return method

    def update_method(self, method_id: str, subject_id: str, display_name: str, role: str) -> Method:
        _admin(role)
        current = self._methods.by_id(method_id)  # type: ignore[attr-defined]
        if current is None:
            raise KnowledgeFault("not_found")
        return self._methods.save(replace(current, subject_id=subject_id, display_name=display_name))  # type: ignore[attr-defined]

    def delete_method(self, method_id: str, role: str) -> None:
        _admin(role)
        if self._methods.by_id(method_id) is None:  # type: ignore[attr-defined]
            raise KnowledgeFault("not_found")
        if any(card.method_id == method_id for card in self._cards.values()):
            raise KnowledgeFault("referenced")
        self._methods.remove(method_id)  # type: ignore[attr-defined]

    def retire_method(self, method_id: str, role: str) -> Method:
        _admin(role)
        current = self._methods.by_id(method_id)  # type: ignore[attr-defined]
        if current is None:
            raise KnowledgeFault("not_found")
        stored = replace(current, status="retired")
        self._methods.replace_method(stored)  # type: ignore[attr-defined]
        return stored

    def list_methods(self, subject_id: str = "") -> tuple[Method, ...]:
        return self._methods.list_methods(subject_id)  # type: ignore[attr-defined]

    def create_node(self, node: TextbookNode, role: str) -> TextbookNode:
        _admin(role)
        if node.node_id in self._nodes:
            raise KnowledgeFault("duplicate")
        return self._store_node(node)

    def update_node(self, node: TextbookNode, role: str) -> TextbookNode:
        _admin(role)
        if node.node_id not in self._nodes:
            raise KnowledgeFault("not_found")
        return self._store_node(node)

    def delete_node(self, node_id: str, role: str) -> None:
        _admin(role)
        if node_id not in self._nodes:
            raise KnowledgeFault("not_found")
        if any(row.parent_id == node_id for row in self._nodes.values()) or self._lessons.get(node_id):
            raise KnowledgeFault("referenced")
        del self._nodes[node_id]
        self._lessons.pop(node_id, None)

    def set_lesson_points(self, node_id: str, point_ids: tuple[str, ...], role: str) -> tuple[str, ...]:
        _admin(role)
        node = self._nodes.get(node_id)
        if node is None:
            raise KnowledgeFault("not_found")
        cleaned = _same_points(self._points, node.subject_id, point_ids)
        self._lessons[node_id] = cleaned
        return cleaned

    def tree(self, subject_id: str, edition: str = "", volume: str = "") -> tuple[tuple[TextbookNode, tuple[str, ...]], ...]:
        rows: list[tuple[TextbookNode, tuple[str, ...]]] = []
        for node in self._ordered_nodes():
            if node.subject_id != subject_id:
                continue
            if edition and node.edition != edition:
                continue
            if volume and node.volume != volume:
                continue
            rows.append((node, self._lessons.get(node.node_id, ())))
        return tuple(rows)

    def create_card(
        self,
        role: str,
        user_id: str,
        card: KnowledgeCard,
        sections: tuple[tuple[str, str], ...],
        source_book: str = "",
        source_page: str = "",
        ocr_crop_file_id: str = "",
        confidence: float | None = None,
        uncertainty_reason: str = "",
    ) -> tuple[KnowledgeCard, CardVersion]:
        checked_card_type(card.card_type)
        if not card.card_id.strip() or not card.subject_id.strip() or not card.title.strip():
            raise KnowledgeFault("invalid")
        if card.card_id in self._cards:
            raise KnowledgeFault("duplicate")
        points = _same_points(self._points, card.subject_id, card.point_ids)
        _same_method(self._methods, card.subject_id, card.method_id)
        score = checked_confidence(confidence)
        crop = checked_crop_file_id(role, ocr_crop_file_id)
        status = initial_card_status(role, card.scope, card.origin, card.status)
        stamp = _stamp()
        stored = KnowledgeCard(
            card.card_id.strip(),
            card.card_type,
            card.subject_id.strip(),
            card.title.strip(),
            card.scope,
            user_id if card.scope == "teacher_private" else "",
            points,
            card.method_id,
            status,
            0,
            1,
            card.origin,
            card.source_ref,
            user_id,
            stamp,
        )
        version = CardVersion(
            stored.card_id,
            1,
            stored.title,
            sections,
            source_book,
            source_page,
            crop,
            score,
            uncertainty_reason.strip(),
            review_status=status,
            created_by=user_id,
            created_at=stamp,
        )
        self._cards[stored.card_id] = stored
        self._versions[stored.card_id] = (version,)
        return stored, version

    def add_version(
        self,
        role: str,
        user_id: str,
        card_id: str,
        title: str,
        sections: tuple[tuple[str, str], ...],
        source_book: str = "",
        source_page: str = "",
        major: bool = False,
        ocr_crop_file_id: str = "",
        confidence: float | None = None,
        uncertainty_reason: str = "",
    ) -> tuple[KnowledgeCard, CardVersion]:
        card = self._need_card(card_id)
        if not can_revise_card(role, user_id, card):
            raise KnowledgeFault("permission_denied")
        if not title.strip():
            raise KnowledgeFault("invalid")
        score = checked_confidence(confidence)
        crop = checked_crop_file_id(role, ocr_crop_file_id)
        review = "pending_review" if card.origin in {"ocr", "ai_draft"} or role != "admin" else "draft"
        version_no = card.latest_version_no + 1
        if any(item.version_no == version_no for item in self._versions.get(card_id, ())):
            raise KnowledgeFault("duplicate")
        stamp = _stamp()
        proposed = title.strip()
        kept_title = card.title if card.active_version_no > 0 else proposed
        stored = replace(card, title=kept_title, latest_version_no=version_no)
        version = CardVersion(
            card_id,
            version_no,
            proposed,
            sections,
            source_book,
            source_page,
            crop,
            score,
            uncertainty_reason.strip(),
            is_major_revision=major,
            review_status=review,
            created_by=user_id,
            created_at=stamp,
        )
        self._cards[card_id] = stored
        self._versions[card_id] = self._versions.get(card_id, ()) + (version,)
        return stored, version

    def approve_version(self, role: str, user_id: str, card_id: str, version_no: int) -> tuple[KnowledgeCard, CardVersion]:
        card = self._need_card(card_id)
        if not can_publish_card(role, user_id, card):
            raise KnowledgeFault("permission_denied")
        version = self._version(card_id, version_no)
        stamp = _stamp()
        approved = replace(version, review_status="approved", approved_by=user_id, approved_at=stamp)
        stored = replace(card, title=version.title, status="approved", active_version_no=version_no)
        self._cards[card_id] = stored
        self._versions[card_id] = tuple(
            approved if item.version_no == version_no else item for item in self._versions[card_id]
        )
        return stored, approved

    def retire_card(self, role: str, user_id: str, card_id: str) -> KnowledgeCard:
        card = self._need_card(card_id)
        if not can_publish_card(role, user_id, card):
            raise KnowledgeFault("permission_denied")
        stored = replace(card, status="retired")
        self._cards[card_id] = stored
        return stored

    def list_cards(
        self,
        role: str,
        user_id: str,
        subject_id: str = "",
        point_id: str = "",
        method_id: str = "",
        card_type: str = "",
        scope: str = "",
        status: str = "",
    ) -> tuple[KnowledgeCard, ...]:
        return filter_cards(
            role,
            user_id,
            tuple(self._cards.values()),
            subject_id=subject_id,
            point_id=point_id,
            method_id=method_id,
            card_type=card_type,
            scope=scope,
            status=status,
        )

    def get_card(self, role: str, user_id: str, card_id: str) -> tuple[KnowledgeCard, tuple[CardVersion, ...]]:
        card = self._need_card(card_id)
        if not can_see_card(role, user_id, card):
            raise KnowledgeFault("permission_denied")
        versions = self._versions.get(card_id, ())
        if card.scope == "org_standard" and role != "admin":
            versions = tuple(
                item for item in versions if item.review_status == "approved" or item.created_by == user_id
            )
        return card, versions

    def card_impact(self, role: str, user_id: str, card_id: str) -> dict[str, object]:
        card, versions = self.get_card(role, user_id, card_id)
        return {
            "card_id": card.card_id,
            "point_count": len(card.point_ids),
            "method_id": card.method_id,
            "active_version_no": card.active_version_no,
            "version_count": len(versions),
        }

    def bind_card(
        self,
        role: str,
        user_id: str,
        card_id: str,
        point_ids: tuple[str, ...],
        method_id: str,
    ) -> KnowledgeCard:
        card = self._need_card(card_id)
        if not can_publish_card(role, user_id, card):
            raise KnowledgeFault("permission_denied")
        points = _same_points(self._points, card.subject_id, point_ids)
        _same_method(self._methods, card.subject_id, method_id)
        stored = replace(card, point_ids=points, method_id=method_id.strip())
        self._cards[card_id] = stored
        return stored

    def reject_version(self, role: str, user_id: str, card_id: str, version_no: int) -> tuple[KnowledgeCard, CardVersion]:
        _admin(role)
        if not user_id:
            raise KnowledgeFault("permission_denied")
        card = self._need_card(card_id)
        if card.scope != "org_standard":
            raise KnowledgeFault("permission_denied")
        version = self._version(card_id, version_no)
        if version.review_status == "approved":
            raise KnowledgeFault("invalid")
        rejected = replace(version, review_status="rejected")
        stored = replace(card, status="draft") if card.active_version_no == 0 else card
        self._cards[card_id] = stored
        self._versions[card_id] = tuple(
            rejected if item.version_no == version_no else item for item in self._versions[card_id]
        )
        return stored, rejected

    def review_queue(self, role: str, subject_id: str = "") -> tuple[dict[str, object], ...]:
        _admin(role)
        points = tuple(self._points.list_points())  # type: ignore[attr-defined]
        return review_items(tuple(self._cards.values()), lambda card_id: self._versions.get(card_id, ()), points, subject_id)

    def preview_pack(self, role: str, raw: bytes) -> dict[str, object]:
        _admin(role)
        return inspect_pack(self.snapshot(), raw).public()

    def apply_pack(self, role: str, user_id: str, raw: bytes, binding: dict[str, str], publish: bool) -> dict[str, object]:
        _admin(role)
        require_binding(binding)
        operation_key = str(binding.get("operation_key") or "").strip()
        if operation_key:
            prior = self._applied.get((user_id, operation_key))
            if prior is not None:
                if prior[0] != binding["preview_token"] or not publish_matches(prior[1], publish):
                    raise KnowledgeFault("pack_preview_changed")
                return json.loads(prior[1])
        report = inspect_pack(self.snapshot(), raw)
        if not report.valid:
            raise KnowledgeFault("validation_failed", extra={"errors": list(report.errors)})
        if not binding_matches(report, binding):
            raise KnowledgeFault("pack_preview_changed")
        commands = plan_writes(
            {row.knowledge_point_id: row for row in self._points.list_points()},  # type: ignore[attr-defined]
            {row.method_id: row for row in self._methods.list_methods()},  # type: ignore[attr-defined]
            dict(self._nodes),
            dict(self._cards),
            report.writes,
            publish=publish,
            actor_id=user_id,
            stamp=_stamp(),
        )
        backup = self._backup()
        try:
            self._execute(commands)
        except Exception:
            self._restore(backup)
            raise
        body = applied_body(report, publish)
        if operation_key:
            self._applied[(user_id, operation_key)] = (
                binding["preview_token"],
                json.dumps(body, ensure_ascii=True, sort_keys=True),
            )
        return body

    def export_pack(self, role: str, subject_id: str, include_retired: bool) -> bytes:
        _admin(role)
        if not subject_id.strip():
            raise KnowledgeFault("invalid")
        return build_zip(self.snapshot(), subject_id.strip(), include_retired)

    def snapshot(self) -> Snap:
        points = tuple(point_row(row) for row in self._points.list_points())  # type: ignore[attr-defined]
        methods = tuple(method_row(row) for row in self._methods.list_methods())  # type: ignore[attr-defined]
        nodes = tuple(node_row(row) for row in self._ordered_nodes())
        cards = tuple(
            card_row(card, self._pack_version(card))
            for card in sorted(self._cards.values(), key=lambda item: item.card_id)
            if card.scope == "org_standard"
        )
        links = getattr(self._tagger, "_point_links", ())
        method_links = getattr(self._tagger, "_method_links", ())
        return Snap(points, methods, nodes, lesson_rows(self._lessons), cards, tag_rows(links, method_links))

    def _store_node(self, node: TextbookNode) -> TextbookNode:
        if node.status not in POINT_STATUSES or node.node_type not in {"edition", "volume", "chapter", "section", "lesson"}:
            raise KnowledgeFault("invalid")
        if not node.node_id.strip() or not node.subject_id.strip() or not node.title.strip():
            raise KnowledgeFault("invalid")
        assert_node_graph(tuple(self._nodes.values()), node)
        self._nodes[node.node_id] = node
        return node

    def _ordered_nodes(self) -> tuple[TextbookNode, ...]:
        rows = list(self._nodes.values())
        rows.sort(key=lambda row: (row.sort_order, row.node_id))
        return tuple(rows)

    def _need_point(self, point_id: str) -> KnowledgePoint:
        point = self._points.by_id(point_id)  # type: ignore[attr-defined]
        if point is None:
            raise KnowledgeFault("not_found")
        return point

    def _need_card(self, card_id: str) -> KnowledgeCard:
        card = self._cards.get(card_id)
        if card is None:
            raise KnowledgeFault("not_found")
        return card

    def _version(self, card_id: str, version_no: int) -> CardVersion:
        for item in self._versions.get(card_id, ()):
            if item.version_no == version_no:
                return item
        raise KnowledgeFault("not_found")

    def _pack_version(self, card: KnowledgeCard) -> CardVersion | None:
        number = card.active_version_no if card.status == "approved" and card.active_version_no > 0 else card.latest_version_no
        for item in self._versions.get(card.card_id, ()):
            if item.version_no == number:
                return item
        return None

    def _point_held(self, point_id: str) -> bool:
        if any(point_id in ids for ids in self._lessons.values()):
            return True
        return any(point_id in card.point_ids for card in self._cards.values())

    def _execute(self, commands: tuple[object, ...]) -> None:
        for command in commands:
            if isinstance(command, PointWrite):
                self._points.replace_point(command.point)  # type: ignore[attr-defined]
            elif isinstance(command, MethodWrite):
                self._methods.replace_method(command.method)  # type: ignore[attr-defined]
            elif isinstance(command, NodeWrite):
                self._nodes[command.node.node_id] = command.node
                self._lessons[command.node.node_id] = command.point_ids
            elif isinstance(command, CardWrite):
                versions = self._versions.get(command.card.card_id, ())
                if any(item.version_no == command.version.version_no for item in versions):
                    raise KnowledgeFault("duplicate")
                self._cards[command.card.card_id] = command.card
                self._versions[command.card.card_id] = versions + (command.version,)
            elif isinstance(command, TagWrite):
                self._tagger.force_points(command.question_version_id, command.point_ids, "")  # type: ignore[attr-defined]
                self._tagger.force_methods(command.question_version_id, command.method_ids)  # type: ignore[attr-defined]

    def _backup(self) -> dict[str, object]:
        return {
            "points": dict(self._points._rows),  # type: ignore[attr-defined]
            "methods": dict(self._methods._rows),  # type: ignore[attr-defined]
            "point_links": list(getattr(self._tagger, "_point_links", ())),
            "method_links": list(getattr(self._tagger, "_method_links", ())),
            "nodes": dict(self._nodes),
            "lessons": dict(self._lessons),
            "cards": dict(self._cards),
            "versions": dict(self._versions),
        }

    def _restore(self, backup: dict[str, object]) -> None:
        self._points._rows.clear()  # type: ignore[attr-defined]
        self._points._rows.update(backup["points"])  # type: ignore[attr-defined]
        self._methods._rows.clear()  # type: ignore[attr-defined]
        self._methods._rows.update(backup["methods"])  # type: ignore[attr-defined]
        tagger = self._tagger
        if hasattr(tagger, "_point_links"):
            tagger._point_links[:] = backup["point_links"]  # type: ignore[attr-defined]
            tagger._method_links[:] = backup["method_links"]  # type: ignore[attr-defined]
        self._nodes = dict(backup["nodes"])  # type: ignore[arg-type]
        self._lessons = dict(backup["lessons"])  # type: ignore[arg-type]
        self._cards = dict(backup["cards"])  # type: ignore[arg-type]
        self._versions = dict(backup["versions"])  # type: ignore[arg-type]


def _admin(role: str) -> None:
    if role != "admin":
        raise KnowledgeFault("permission_denied")


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _same_points(points: object, subject_id: str, point_ids: tuple[str, ...]) -> tuple[str, ...]:
    cleaned: list[str] = []
    for point_id in point_ids:
        if not point_id:
            continue
        row = points.by_id(point_id)  # type: ignore[attr-defined]
        if row is None:
            raise KnowledgeFault("not_found")
        if row.subject_id != subject_id:
            raise KnowledgeFault("subject_mismatch")
        if point_id not in cleaned:
            cleaned.append(point_id)
    return tuple(cleaned)


def _same_method(methods: object, subject_id: str, method_id: str) -> None:
    if not method_id:
        return
    row = methods.by_id(method_id)  # type: ignore[attr-defined]
    if row is None:
        raise KnowledgeFault("not_found")
    if row.subject_id != subject_id:
        raise KnowledgeFault("subject_mismatch")


