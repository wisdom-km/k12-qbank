"""Pure knowledge rules. No database and no HTTP."""

from __future__ import annotations

from backend.knowledge.models import (
    CARD_STATUSES,
    CARD_TYPES,
    NODE_TYPES,
    ORIGINS,
    POINT_STATUSES,
    SCOPES,
    KnowledgeCard,
    KnowledgeFault,
    KnowledgePoint,
    TextbookNode,
)


def assert_point_graph(existing: tuple[KnowledgePoint, ...], point: KnowledgePoint) -> None:
    """Refuse a missing parent or a cycle through parents and prerequisites."""
    if point.status not in POINT_STATUSES:
        raise KnowledgeFault("invalid")
    rows = {row.knowledge_point_id: row for row in existing}
    rows[point.knowledge_point_id] = point
    parent = point.parent_id.strip()
    if parent and parent != point.knowledge_point_id and parent not in rows:
        raise KnowledgeFault("not_found")
    edges = {
        row.knowledge_point_id: _point_edges(row, rows)
        for row in rows.values()
    }
    if _returns(edges, point.knowledge_point_id):
        raise KnowledgeFault("knowledge_cycle_detected")


def assert_node_graph(existing: tuple[TextbookNode, ...], node: TextbookNode) -> None:
    if node.node_type not in NODE_TYPES or node.status not in POINT_STATUSES:
        raise KnowledgeFault("invalid")
    rows = {row.node_id: row for row in existing}
    rows[node.node_id] = node
    parent = node.parent_id.strip()
    if parent and parent != node.node_id and parent not in rows:
        raise KnowledgeFault("not_found")
    edges = {row.node_id: ((row.parent_id.strip(),) if row.parent_id.strip() else ()) for row in rows.values()}
    if _returns(edges, node.node_id):
        raise KnowledgeFault("knowledge_cycle_detected")


def point_referenced(point_id: str, points: tuple[KnowledgePoint, ...]) -> bool:
    for row in points:
        if row.knowledge_point_id == point_id:
            continue
        if row.parent_id == point_id or point_id in row.prerequisite_ids:
            return True
    return False


def initial_card_status(role: str, scope: str, origin: str, requested: str) -> str:
    if scope not in SCOPES or origin not in ORIGINS:
        raise KnowledgeFault("invalid")
    if origin in {"ocr", "ai_draft"}:
        if role not in {"admin", "teacher"}:
            raise KnowledgeFault("permission_denied")
        return "pending_review"
    if scope == "teacher_private":
        if role not in {"admin", "teacher"}:
            raise KnowledgeFault("permission_denied")
        if requested in {"draft", "pending_review"}:
            return requested
        return "draft"
    if role == "teacher":
        return "pending_review"
    if role != "admin":
        raise KnowledgeFault("permission_denied")
    if requested in {"draft", "pending_review"}:
        return requested
    return "draft"


def can_see_card(role: str, user_id: str, card: KnowledgeCard) -> bool:
    if card.scope == "teacher_private":
        return card.owner_user_id == user_id and role in {"admin", "teacher"}
    if role == "admin":
        return True
    if role != "teacher":
        return False
    if card.status == "approved":
        return True
    return card.created_by == user_id and card.status in {"draft", "pending_review"}


def can_revise_card(role: str, user_id: str, card: KnowledgeCard) -> bool:
    if card.scope == "teacher_private":
        return card.owner_user_id == user_id and role in {"admin", "teacher"}
    if role == "admin":
        return True
    if role != "teacher":
        return False
    if card.status in {"draft", "pending_review"} and card.created_by != user_id:
        return False
    return card.status != "retired"


def can_publish_card(role: str, user_id: str, card: KnowledgeCard) -> bool:
    if card.scope == "org_standard":
        return role == "admin"
    return card.owner_user_id == user_id and role in {"admin", "teacher"}


def checked_card_type(value: str) -> str:
    if value not in CARD_TYPES:
        raise KnowledgeFault("invalid")
    return value


def checked_card_status(value: str) -> str:
    if value not in CARD_STATUSES:
        raise KnowledgeFault("invalid")
    return value


def merged_point(source: KnowledgePoint, target: KnowledgePoint) -> KnowledgePoint:
    if source.knowledge_point_id == target.knowledge_point_id or target.status == "retired":
        raise KnowledgeFault("invalid")
    if source.subject_id != target.subject_id:
        raise KnowledgeFault("subject_mismatch")
    from dataclasses import replace

    return replace(source, status="retired", merged_into_id=target.knowledge_point_id)


def filter_cards(
    role: str,
    user_id: str,
    cards: tuple[KnowledgeCard, ...],
    *,
    subject_id: str = "",
    point_id: str = "",
    method_id: str = "",
    card_type: str = "",
    scope: str = "",
    status: str = "",
) -> tuple[KnowledgeCard, ...]:
    found: list[KnowledgeCard] = []
    for card in cards:
        if not can_see_card(role, user_id, card):
            continue
        if subject_id and card.subject_id != subject_id:
            continue
        if point_id and point_id not in card.point_ids:
            continue
        if method_id and card.method_id != method_id:
            continue
        if card_type and card.card_type != card_type:
            continue
        if scope and card.scope != scope:
            continue
        if status and card.status != status:
            continue
        found.append(card)
    found.sort(key=lambda card: card.card_id)
    return tuple(found)


def _point_edges(row: KnowledgePoint, rows: dict[str, KnowledgePoint]) -> tuple[str, ...]:
    found: list[str] = []
    parent = row.parent_id.strip()
    if parent:
        found.append(parent)
    for item in row.prerequisite_ids:
        cleaned = item.strip()
        if cleaned and cleaned in rows:
            found.append(cleaned)
    return tuple(found)


def _returns(edges: dict[str, tuple[str, ...]], start: str) -> bool:
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        for nxt in edges.get(node, ()):
            if nxt == start:
                return True
            if nxt in seen:
                continue
            seen.add(nxt)
            stack.append(nxt)
    return False
