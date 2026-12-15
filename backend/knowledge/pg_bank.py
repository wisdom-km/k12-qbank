"""PostgreSQL textbook tree, cards, and knowledge packs. SQL stays in pg_rows.py."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from backend.knowledge.models import CardVersion, KnowledgeCard, KnowledgeFault, KnowledgePoint, Method, TextbookNode
from backend.knowledge.pack_io import build_zip, inspect_pack
from backend.knowledge.pack_plan import applied_body, binding_matches, plan_writes, publish_matches, require_binding
from backend.knowledge.pg import _now, _run
from backend.knowledge.pg_rows import (
    _admin,
    _card_by_id,
    _cards,
    _context,
    _count,
    _execute,
    _insert_card,
    _insert_version,
    _lesson_map,
    _linked_points,
    _node_by_id,
    _nodes,
    _put_node,
    _same_method,
    _same_points,
    _snap,
    _stamp,
    _mark_review,
    _upsert_card,
    _version,
    _version_exists,
    _versions,
)
from backend.knowledge.rules import (
    can_publish_card,
    can_revise_card,
    can_see_card,
    checked_card_type,
    checked_confidence,
    checked_crop_file_id,
    review_items,
    filter_cards,
    initial_card_status,
    merged_point,
)


class PgKnowledgeBank:
    def __init__(self, pool: object, points: object, methods: object, tagger: object) -> None:
        self._pool = pool
        self._points = points
        self._methods = methods
        self._tagger = tagger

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

        def work(conn: Any) -> dict[str, object]:
            return {
                "point_id": point_id,
                "question_count": _count(conn, "SELECT count(DISTINCT question_version_id) FROM question_knowledge_tags WHERE point_id = %s", (point_id,)),
                "textbook_lesson_count": _count(conn, "SELECT count(DISTINCT node_id) FROM textbook_lesson_points WHERE point_id = %s", (point_id,)),
                "card_count": _count(conn, "SELECT count(*) FROM knowledge_cards WHERE %s = ANY(point_ids)", (point_id,)),
                "child_point_count": _count(conn, "SELECT count(*) FROM knowledge_points WHERE parent_id = %s", (point_id,)),
                "dependent_point_count": _count(conn, "SELECT count(*) FROM knowledge_points WHERE %s = ANY(prerequisite_ids)", (point_id,)),
            }

        return _run(self._pool, work)

    def peer_point_ids(self, point_id: str) -> tuple[str, ...]:
        def work(conn: Any) -> tuple[str, ...]:
            found: list[str] = []
            for ids in _lesson_map(conn).values():
                if point_id not in ids:
                    continue
                for other in ids:
                    if other != point_id and other not in found:
                        found.append(other)
            return tuple(found)

        return _run(self._pool, work)

    def point_of(self, point_id: str) -> KnowledgePoint | None:
        return self._points.by_id(point_id)  # type: ignore[attr-defined]

    def method_of(self, method_id: str) -> Method | None:
        return self._methods.by_id(method_id)  # type: ignore[attr-defined]

    def delete_point(self, point_id: str, role: str) -> None:
        _admin(role)
        self._need_point(point_id)
        held = _run(
            self._pool,
            lambda conn: _count(conn, "SELECT count(*) FROM textbook_lesson_points WHERE point_id = %s", (point_id,))
            + _count(conn, "SELECT count(*) FROM knowledge_cards WHERE %s = ANY(point_ids)", (point_id,)),
        )
        if held:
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
        held = _run(self._pool, lambda conn: _count(conn, "SELECT count(*) FROM knowledge_cards WHERE method_id = %s", (method_id,)))
        if held:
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

        def work(conn: Any) -> TextbookNode:
            if _node_by_id(conn, node.node_id) is not None:
                raise KnowledgeFault("duplicate")
            _put_node(conn, node)
            return node

        return _run(self._pool, work)

    def update_node(self, node: TextbookNode, role: str) -> TextbookNode:
        _admin(role)

        def work(conn: Any) -> TextbookNode:
            if _node_by_id(conn, node.node_id) is None:
                raise KnowledgeFault("not_found")
            _put_node(conn, node)
            return node

        return _run(self._pool, work)

    def delete_node(self, node_id: str, role: str) -> None:
        _admin(role)

        def work(conn: Any) -> None:
            if _node_by_id(conn, node_id) is None:
                raise KnowledgeFault("not_found")
            children = _count(conn, "SELECT count(*) FROM textbook_nodes WHERE parent_id = %s", (node_id,))
            links = _count(conn, "SELECT count(*) FROM textbook_lesson_points WHERE node_id = %s", (node_id,))
            if children or links:
                raise KnowledgeFault("referenced")
            conn.execute("DELETE FROM textbook_nodes WHERE node_id = %s", (node_id,))

        _run(self._pool, work)

    def set_lesson_points(self, node_id: str, point_ids: tuple[str, ...], role: str) -> tuple[str, ...]:
        _admin(role)

        def work(conn: Any) -> tuple[str, ...]:
            node = _node_by_id(conn, node_id)
            if node is None:
                raise KnowledgeFault("not_found")
            cleaned = _linked_points(conn, node.subject_id, point_ids)
            conn.execute("DELETE FROM textbook_lesson_points WHERE node_id = %s", (node_id,))
            for index, point_id in enumerate(cleaned):
                conn.execute(
                    """
                    INSERT INTO textbook_lesson_points (node_id, point_id, sort_order, created_at)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (node_id, point_id, index, _now()),
                )
            return cleaned

        return _run(self._pool, work)

    def tree(self, subject_id: str, edition: str = "", volume: str = "") -> tuple[tuple[TextbookNode, tuple[str, ...]], ...]:
        def work(conn: Any) -> tuple[tuple[TextbookNode, tuple[str, ...]], ...]:
            mapping = _lesson_map(conn)
            rows: list[tuple[TextbookNode, tuple[str, ...]]] = []
            for node in _nodes(conn):
                if node.subject_id != subject_id:
                    continue
                if edition and node.edition != edition:
                    continue
                if volume and node.volume != volume:
                    continue
                rows.append((node, mapping.get(node.node_id, ())))
            return tuple(rows)

        return _run(self._pool, work)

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

        def work(conn: Any) -> tuple[KnowledgeCard, CardVersion]:
            if _card_by_id(conn, stored.card_id) is not None:
                raise KnowledgeFault("duplicate")
            _insert_card(conn, stored)
            _insert_version(conn, version)
            return stored, version

        return _run(self._pool, work)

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
        score = checked_confidence(confidence)
        crop = checked_crop_file_id(role, ocr_crop_file_id)
        reason = uncertainty_reason.strip()

        def work(conn: Any) -> tuple[KnowledgeCard, CardVersion]:
            card = _card_by_id(conn, card_id)
            if card is None:
                raise KnowledgeFault("not_found")
            if not can_revise_card(role, user_id, card):
                raise KnowledgeFault("permission_denied")
            if not title.strip():
                raise KnowledgeFault("invalid")
            review = "pending_review" if card.origin in {"ocr", "ai_draft"} or role != "admin" else "draft"
            version_no = card.latest_version_no + 1
            if _version_exists(conn, card_id, version_no):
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
                reason,
                is_major_revision=major,
                review_status=review,
                created_by=user_id,
                created_at=stamp,
            )
            _upsert_card(conn, stored)
            _insert_version(conn, version)
            return stored, version

        return _run(self._pool, work)

    def approve_version(self, role: str, user_id: str, card_id: str, version_no: int) -> tuple[KnowledgeCard, CardVersion]:
        def work(conn: Any) -> tuple[KnowledgeCard, CardVersion]:
            card = _card_by_id(conn, card_id)
            if card is None:
                raise KnowledgeFault("not_found")
            if not can_publish_card(role, user_id, card):
                raise KnowledgeFault("permission_denied")
            version = _version(conn, card_id, version_no)
            stamp = _stamp()
            approved = replace(version, review_status="approved", approved_by=user_id, approved_at=stamp)
            stored = replace(card, title=version.title, status="approved", active_version_no=version_no)
            conn.execute(
                """
                UPDATE knowledge_card_versions
                SET review_status = 'approved', approved_by = %s, approved_at = %s
                WHERE card_id = %s AND version_no = %s
                """,
                (user_id, stamp, card_id, version_no),
            )
            _upsert_card(conn, stored)
            return stored, approved

        return _run(self._pool, work)

    def retire_card(self, role: str, user_id: str, card_id: str) -> KnowledgeCard:
        def work(conn: Any) -> KnowledgeCard:
            card = _card_by_id(conn, card_id)
            if card is None:
                raise KnowledgeFault("not_found")
            if not can_publish_card(role, user_id, card):
                raise KnowledgeFault("permission_denied")
            stored = replace(card, status="retired")
            _upsert_card(conn, stored)
            return stored

        return _run(self._pool, work)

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
        cards = _run(self._pool, lambda conn: tuple(_cards(conn)))
        return filter_cards(
            role,
            user_id,
            cards,
            subject_id=subject_id,
            point_id=point_id,
            method_id=method_id,
            card_type=card_type,
            scope=scope,
            status=status,
        )

    def get_card(self, role: str, user_id: str, card_id: str) -> tuple[KnowledgeCard, tuple[CardVersion, ...]]:
        def work(conn: Any) -> tuple[KnowledgeCard, tuple[CardVersion, ...]]:
            card = _card_by_id(conn, card_id)
            if card is None:
                raise KnowledgeFault("not_found")
            if not can_see_card(role, user_id, card):
                raise KnowledgeFault("permission_denied")
            versions = _versions(conn, card_id)
            if card.scope == "org_standard" and role != "admin":
                versions = tuple(
                    item for item in versions if item.review_status == "approved" or item.created_by == user_id
                )
            return card, versions

        return _run(self._pool, work)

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
        def load(conn: Any) -> KnowledgeCard:
            card = _card_by_id(conn, card_id)
            if card is None:
                raise KnowledgeFault("not_found")
            if not can_publish_card(role, user_id, card):
                raise KnowledgeFault("permission_denied")
            return card

        card = _run(self._pool, load)
        points = _same_points(self._points, card.subject_id, point_ids)
        _same_method(self._methods, card.subject_id, method_id)
        stored = replace(card, point_ids=points, method_id=method_id.strip())

        def save(conn: Any) -> KnowledgeCard:
            _upsert_card(conn, stored)
            return stored

        return _run(self._pool, save)

    def reject_version(self, role: str, user_id: str, card_id: str, version_no: int) -> tuple[KnowledgeCard, CardVersion]:
        _admin(role)
        if not user_id:
            raise KnowledgeFault("permission_denied")

        def work(conn: Any) -> tuple[KnowledgeCard, CardVersion]:
            card = _card_by_id(conn, card_id)
            if card is None:
                raise KnowledgeFault("not_found")
            if card.scope != "org_standard":
                raise KnowledgeFault("permission_denied")
            version = _version(conn, card_id, version_no)
            if version.review_status == "approved":
                raise KnowledgeFault("invalid")
            rejected = replace(version, review_status="rejected")
            stored = replace(card, status="draft") if card.active_version_no == 0 else card
            _mark_review(conn, card_id, version_no, "rejected")
            if stored is not card:
                _upsert_card(conn, stored)
            return stored, rejected

        return _run(self._pool, work)

    def review_queue(self, role: str, subject_id: str = "") -> tuple[dict[str, object], ...]:
        _admin(role)
        points = tuple(self._points.list_points())  # type: ignore[attr-defined]

        def work(conn: Any) -> tuple[dict[str, object], ...]:
            cards = tuple(_cards(conn))
            return review_items(cards, lambda card_id: _versions(conn, card_id), points, subject_id)

        return _run(self._pool, work)

    def preview_pack(self, role: str, raw: bytes) -> dict[str, object]:
        _admin(role)
        snap = _run(self._pool, _snap)
        return inspect_pack(snap, raw).public()

    def apply_pack(self, role: str, user_id: str, raw: bytes, binding: dict[str, str], publish: bool) -> dict[str, object]:
        _admin(role)
        require_binding(binding)
        operation_key = str(binding.get("operation_key") or "").strip()

        def work(conn: Any) -> dict[str, object]:
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('k12.knowledge.pack'))")
            if operation_key:
                prior = conn.execute(
                    """
                    SELECT preview_token, summary_json
                    FROM knowledge_pack_apply
                    WHERE actor_user_id = %s AND operation_key = %s
                    """,
                    (user_id, operation_key),
                ).fetchone()
                if prior is not None:
                    if str(prior[0]) != binding["preview_token"] or not publish_matches(str(prior[1]), publish):
                        raise KnowledgeFault("pack_preview_changed")
                    return json.loads(str(prior[1]))
            snap, points, methods, nodes, cards = _context(conn)
            report = inspect_pack(snap, raw)
            if not report.valid:
                raise KnowledgeFault("validation_failed", extra={"errors": list(report.errors)})
            if not binding_matches(report, binding):
                raise KnowledgeFault("pack_preview_changed")
            commands = plan_writes(
                points,
                methods,
                nodes,
                cards,
                report.writes,
                publish=publish,
                actor_id=user_id,
                stamp=_stamp(),
            )
            _execute(conn, commands)
            body = applied_body(report, publish)
            if operation_key:
                conn.execute(
                    """
                    INSERT INTO knowledge_pack_apply (
                        actor_user_id, operation_key, preview_token, summary_json, applied_at
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (user_id, operation_key, binding["preview_token"], json.dumps(body, ensure_ascii=True, sort_keys=True), _now()),
                )
            return body

        return _run(self._pool, work)

    def export_pack(self, role: str, subject_id: str, include_retired: bool) -> bytes:
        _admin(role)
        if not subject_id.strip():
            raise KnowledgeFault("invalid")
        snap = _run(self._pool, _snap)
        return build_zip(snap, subject_id.strip(), include_retired)

    def _need_point(self, point_id: str) -> KnowledgePoint:
        point = self._points.by_id(point_id)  # type: ignore[attr-defined]
        if point is None:
            raise KnowledgeFault("not_found")
        return point

