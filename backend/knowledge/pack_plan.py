"""Pure pack apply plan. No database and no HTTP."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace

from backend.knowledge.models import (
    CardVersion,
    KnowledgeCard,
    KnowledgeFault,
    KnowledgePoint,
    Method,
    QuestionKnowledge,
    QuestionMethod,
    TextbookNode,
)
from backend.knowledge.pack_io import section_body
from backend.knowledge.rules import assert_node_graph, assert_point_graph


@dataclass(frozen=True)
class PointWrite:
    point: KnowledgePoint


@dataclass(frozen=True)
class MethodWrite:
    method: Method


@dataclass(frozen=True)
class NodeWrite:
    node: TextbookNode
    point_ids: tuple[str, ...]


@dataclass(frozen=True)
class CardWrite:
    card: KnowledgeCard
    version: CardVersion


@dataclass(frozen=True)
class TagWrite:
    question_version_id: str
    point_ids: tuple[str, ...]
    method_ids: tuple[str, ...]


def require_binding(binding: dict[str, str]) -> None:
    for key in ("preview_token", "expected_pack_sha256", "expected_knowledge_revision", "expected_plan_digest"):
        if not str(binding.get(key) or "").strip():
            raise KnowledgeFault("pack_preview_required")


def binding_matches(report: object, binding: dict[str, str]) -> bool:
    return (
        str(getattr(report, "pack_sha256", "")) == binding.get("expected_pack_sha256", "")
        and str(getattr(report, "knowledge_revision", "")) == binding.get("expected_knowledge_revision", "")
        and str(getattr(report, "plan_digest", "")) == binding.get("expected_plan_digest", "")
        and str(getattr(report, "preview_token", "")) == binding.get("preview_token", "")
    )


def point_row(point: KnowledgePoint) -> tuple[str, ...]:
    return (
        point.knowledge_point_id,
        point.subject_id,
        point.grade_band,
        point.display_name,
        point.parent_id,
        ";".join(point.prerequisite_ids),
        point.chapter_name,
        point.status,
    )


def method_row(method: Method) -> tuple[str, ...]:
    return (method.method_id, method.subject_id, method.display_name, method.status)


def node_row(node: TextbookNode) -> tuple[str, ...]:
    return (
        node.node_id,
        node.subject_id,
        node.edition,
        node.volume,
        node.parent_id,
        node.node_type,
        node.title,
        str(node.sort_order),
        node.status,
    )


def lesson_rows(mapping: dict[str, tuple[str, ...]]) -> tuple[tuple[str, ...], ...]:
    rows: list[tuple[str, ...]] = []
    for node_id in sorted(mapping):
        for index, point_id in enumerate(mapping[node_id]):
            rows.append((node_id, point_id, str(index)))
    return tuple(rows)


def card_row(card: KnowledgeCard, version: CardVersion | None) -> tuple[str, ...]:
    sections = () if version is None else version.sections
    return (
        card.card_id,
        card.card_type,
        card.subject_id,
        card.title,
        card.scope,
        card.origin,
        ";".join(card.point_ids),
        card.method_id,
        card.status,
        section_body(sections),
        "" if version is None else version.source_book,
        "" if version is None else version.source_page,
    )


def tag_rows(
    point_links: tuple[QuestionKnowledge, ...] | list[QuestionKnowledge],
    method_links: tuple[QuestionMethod, ...] | list[QuestionMethod],
) -> tuple[tuple[str, ...], ...]:
    grouped: dict[str, dict[str, object]] = {}
    for link in point_links:
        slot = grouped.setdefault(link.question_version_id, {"primary": "", "support": [], "methods": []})
        if link.role == "primary" and not slot["primary"]:
            slot["primary"] = link.knowledge_point_id
        elif link.knowledge_point_id not in slot["support"]:  # type: ignore[operator]
            slot["support"].append(link.knowledge_point_id)  # type: ignore[attr-defined]
    for link in method_links:
        slot = grouped.get(link.question_version_id)
        if slot is None or not slot["primary"]:
            continue
        if link.method_id not in slot["methods"]:  # type: ignore[operator]
            slot["methods"].append(link.method_id)  # type: ignore[attr-defined]
    rows: list[tuple[str, ...]] = []
    for question_id in sorted(grouped):
        slot = grouped[question_id]
        if not slot["primary"]:
            continue
        rows.append(
            (
                question_id,
                str(slot["primary"]),
                ";".join(slot["support"]),  # type: ignore[arg-type]
                ";".join(slot["methods"]),  # type: ignore[arg-type]
            )
        )
    return tuple(rows)


def plan_writes(
    points: dict[str, KnowledgePoint],
    methods: dict[str, Method],
    nodes: dict[str, TextbookNode],
    cards: dict[str, KnowledgeCard],
    writes: dict[str, tuple[dict[str, object], ...]],
    *,
    publish: bool,
    actor_id: str,
    stamp: str,
) -> tuple[object, ...]:
    commands: list[object] = []
    projected_points = dict(points)
    written_points: list[KnowledgePoint] = []
    for row in _topo(writes.get("points", ()), "point_id", "parent_id"):
        point = _point_from(projected_points.get(str(row["point_id"])), row, publish)
        projected_points[point.knowledge_point_id] = point
        written_points.append(point)
        commands.append(PointWrite(point))
    for point in written_points:
        assert_point_graph(tuple(projected_points.values()), point)

    for row in writes.get("methods", ()):
        commands.append(MethodWrite(_method_from(methods.get(str(row["method_id"])), row, publish)))

    projected_nodes = dict(nodes)
    written_nodes: list[TextbookNode] = []
    node_points: list[tuple[TextbookNode, tuple[str, ...]]] = []
    for row in _topo(writes.get("nodes", ()), "node_id", "parent_id"):
        node, linked = _node_from(projected_nodes.get(str(row["node_id"])), row, publish)
        projected_nodes[node.node_id] = node
        written_nodes.append(node)
        node_points.append((node, linked))
    for node in written_nodes:
        assert_node_graph(tuple(projected_nodes.values()), node)
    for node, linked in node_points:
        commands.append(NodeWrite(node, linked))

    for row in writes.get("cards", ()):
        commands.append(CardWrite(*_card_from(cards.get(str(row["card_id"])), row, publish, actor_id, stamp)))

    for row in writes.get("tags", ()):
        commands.append(
            TagWrite(
                str(row["question_version_id"]),
                (str(row["primary_point_id"]),) + tuple(str(item) for item in row["support_point_ids"]),
                tuple(str(item) for item in row["method_ids"]),
            )
        )
    return tuple(commands)


def applied_body(report: object, publish: bool) -> dict[str, object]:
    body = dict(report.public())  # type: ignore[attr-defined]
    body["applied"] = True
    body["publish"] = 1 if publish else 0
    return body


def publish_matches(summary: str, publish: bool) -> bool:
    body = json.loads(summary)
    recorded = 0 if not isinstance(body, dict) else body.get("publish", 0)
    return int(recorded) == (1 if publish else 0)


def _point_from(current: KnowledgePoint | None, row: dict[str, object], publish: bool) -> KnowledgePoint:
    status = _kept_status(str(row["status"]), publish)
    version = 1 if current is None else current.current_version + 1
    merged = "" if current is None else current.merged_into_id
    return KnowledgePoint(
        str(row["point_id"]),
        str(row["subject_id"]),
        str(row["name"]),
        str(row["chapter_name"]),
        str(row["grade_band"]),
        str(row["parent_id"]),
        tuple(str(item) for item in row["prerequisite_ids"]),
        status,
        version,
        merged,
    )


def _method_from(current: Method | None, row: dict[str, object], publish: bool) -> Method:
    return Method(
        str(row["method_id"]),
        str(row["subject_id"]),
        str(row["display_name"]),
        _kept_status(str(row["status"]), publish),
        1 if current is None else current.current_version + 1,
    )


def _node_from(
    current: TextbookNode | None,
    row: dict[str, object],
    publish: bool,
) -> tuple[TextbookNode, tuple[str, ...]]:
    status = _kept_status(str(row.get("status") or "approved"), publish)
    node = TextbookNode(
        str(row["node_id"]),
        str(row["subject_id"]),
        str(row["edition"]),
        str(row["volume"]),
        str(row["parent_id"]),
        str(row["node_type"]),
        str(row["title"]),
        int(row["sort_order"]),
        status,
    )
    if current is not None and current.status == "retired" and status != "retired":
        node = replace(node, status=status)
    return node, tuple(str(item) for item in row["point_ids"])


def _card_from(
    current: KnowledgeCard | None,
    row: dict[str, object],
    publish: bool,
    actor_id: str,
    stamp: str,
) -> tuple[KnowledgeCard, CardVersion]:
    origin = str(row["origin"])
    file_status = str(row["status"])
    if file_status == "retired":
        card_status, review_status = "retired", "draft"
    elif origin in {"ocr", "ai_draft"}:
        card_status, review_status = "pending_review", "pending_review"
    elif publish:
        card_status, review_status = "approved", "approved"
    else:
        card_status, review_status = "pending_review", "pending_review"
    sections = _sections(row["sections"])
    scope = str(row["scope"])
    version_no = 1 if current is None else current.latest_version_no + 1
    if current is None:
        active = version_no if card_status == "approved" else 0
        owner = actor_id if scope == "teacher_private" else ""
        created_by = actor_id
        created_at = stamp
    else:
        active = version_no if card_status == "approved" else current.active_version_no
        owner = current.owner_user_id or (actor_id if scope == "teacher_private" else "")
        created_by = current.created_by
        created_at = current.created_at
    card = KnowledgeCard(
        str(row["card_id"]),
        str(row["card_type"]),
        str(row["subject_id"]),
        str(row["title"]),
        scope,
        owner,
        tuple(str(item) for item in row["point_ids"]),
        str(row["method_id"]),
        card_status,
        active,
        version_no,
        origin,
        current.source_ref if current is not None else "",
        created_by,
        created_at,
    )
    version = CardVersion(
        card.card_id,
        version_no,
        card.title,
        sections,
        str(row["source_book"]),
        str(row["source_page"]),
        review_status=review_status,
        created_by=actor_id,
        created_at=stamp,
        approved_by=actor_id if review_status == "approved" else "",
        approved_at=stamp if review_status == "approved" else "",
    )
    return card, version


def _sections(raw: object) -> tuple[tuple[str, str], ...]:
    found: list[tuple[str, str]] = []
    for item in raw:  # type: ignore[union-attr]
        if isinstance(item, dict):
            found.append((str(item.get("heading", "")), str(item.get("body", ""))))
        else:
            found.append((str(item[0]), str(item[1])))
    return tuple(found)


def _kept_status(file_status: str, publish: bool) -> str:
    if file_status == "retired":
        return "retired"
    return "approved" if publish else "draft"


def _topo(rows: tuple[dict[str, object], ...] | list[dict[str, object]], id_key: str, parent_key: str) -> tuple[dict[str, object], ...]:
    pending = {str(row[id_key]): row for row in rows}
    ordered: list[dict[str, object]] = []
    while pending:
        ready = [
            row
            for row in pending.values()
            if not str(row.get(parent_key) or "") or str(row.get(parent_key)) not in pending
        ]
        if not ready:
            ready = list(pending.values())
        for row in sorted(ready, key=lambda item: str(item[id_key])):
            ordered.append(row)
            pending.pop(str(row[id_key]), None)
    return tuple(ordered)
