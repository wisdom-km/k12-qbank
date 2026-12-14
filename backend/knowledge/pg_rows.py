"""PostgreSQL knowledge rows. SQL stays in this file."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from backend.knowledge.models import (
    NODE_TYPES,
    POINT_STATUSES,
    CardVersion,
    KnowledgeCard,
    KnowledgeFault,
    KnowledgePoint,
    Method,
    QuestionKnowledge,
    QuestionMethod,
    TextbookNode,
)
from backend.knowledge.pack_io import Snap
from backend.knowledge.pack_plan import (
    CardWrite,
    MethodWrite,
    NodeWrite,
    PointWrite,
    TagWrite,
    card_row,
    lesson_rows,
    method_row,
    node_row,
    point_row,
    tag_rows,
)
from backend.knowledge.pg import _method, _now, _point
from backend.knowledge.rules import assert_node_graph


_POINT_SQL = """
SELECT point_id, subject_id, name, chapter_name, grade_band, parent_id, prerequisite_ids,
       status, current_version, merged_into_id
FROM knowledge_points
ORDER BY point_id
"""
_METHOD_SQL = """
SELECT method_id, subject_id, display_name, status, current_version
FROM knowledge_methods
ORDER BY method_id
"""
_NODE_SQL = """
SELECT node_id, subject_id, edition, volume, parent_id, node_type, title, sort_order, status
FROM textbook_nodes
ORDER BY sort_order, node_id
"""
_LESSON_SQL = """
SELECT node_id, point_id, sort_order
FROM textbook_lesson_points
ORDER BY node_id, sort_order, point_id
"""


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


def _linked_points(conn: Any, subject_id: str, point_ids: tuple[str, ...]) -> tuple[str, ...]:
    """Resolve lesson points on the caller's connection. Do not open another one."""
    cleaned: list[str] = []
    for point_id in point_ids:
        if not point_id:
            continue
        row = conn.execute("SELECT subject_id FROM knowledge_points WHERE point_id = %s", (point_id,)).fetchone()
        if row is None:
            raise KnowledgeFault("not_found")
        if str(row[0]) != subject_id:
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


def _all(conn: Any, statement: str, params: tuple[object, ...] = ()) -> tuple[tuple[object, ...], ...]:
    return tuple(conn.execute(statement, params).fetchall())


def _count(conn: Any, statement: str, params: tuple[object, ...]) -> int:
    row = conn.execute(statement, params).fetchone()
    return 0 if row is None else int(row[0])


def _texts(raw: object) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(str(item) for item in raw)  # type: ignore[union-attr]


def _when(value: object) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()  # type: ignore[no-any-return]
    return str(value)


def _sections(raw: object) -> tuple[tuple[str, str], ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        raw = json.loads(raw)
    found: list[tuple[str, str]] = []
    for item in raw:  # type: ignore[union-attr]
        if isinstance(item, dict):
            found.append((str(item.get("heading", "")), str(item.get("body", ""))))
        else:
            found.append((str(item[0]), str(item[1])))
    return tuple(found)


def _nodes(conn: Any) -> tuple[TextbookNode, ...]:
    rows = []
    for row in _all(conn, _NODE_SQL):
        rows.append(
            TextbookNode(
                str(row[0]),
                str(row[1]),
                str(row[2] or ""),
                str(row[3] or ""),
                str(row[4] or ""),
                str(row[5]),
                str(row[6]),
                int(row[7] or 0),
                str(row[8] or "approved"),
            )
        )
    return tuple(rows)


def _node_by_id(conn: Any, node_id: str) -> TextbookNode | None:
    for node in _nodes(conn):
        if node.node_id == node_id:
            return node
    return None


def _lesson_map(conn: Any) -> dict[str, tuple[str, ...]]:
    mapping: dict[str, list[str]] = {}
    for row in _all(conn, _LESSON_SQL):
        mapping.setdefault(str(row[0]), []).append(str(row[1]))
    return {key: tuple(value) for key, value in mapping.items()}


def _put_node(conn: Any, node: TextbookNode) -> None:
    if node.status not in POINT_STATUSES or node.node_type not in NODE_TYPES:
        raise KnowledgeFault("invalid")
    if not node.node_id.strip() or not node.subject_id.strip() or not node.title.strip():
        raise KnowledgeFault("invalid")
    assert_node_graph(_nodes(conn), node)
    conn.execute(
        """
        INSERT INTO textbook_nodes (
            node_id, subject_id, edition, volume, parent_id, node_type, title, sort_order, status, created_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (node_id) DO UPDATE SET
            subject_id = EXCLUDED.subject_id,
            edition = EXCLUDED.edition,
            volume = EXCLUDED.volume,
            parent_id = EXCLUDED.parent_id,
            node_type = EXCLUDED.node_type,
            title = EXCLUDED.title,
            sort_order = EXCLUDED.sort_order,
            status = EXCLUDED.status,
            updated_at = now()
        """,
        (
            node.node_id,
            node.subject_id,
            node.edition,
            node.volume,
            node.parent_id,
            node.node_type,
            node.title,
            node.sort_order,
            node.status,
            _now(),
        ),
    )


def _cards(conn: Any) -> tuple[KnowledgeCard, ...]:
    rows = _all(
        conn,
        """
        SELECT card_id, card_type, subject_id, title, scope, owner_user_id, point_ids, method_id,
               status, active_version_no, latest_version_no, origin, source_ref, created_by, created_at
        FROM knowledge_cards
        ORDER BY card_id
        """,
    )
    return tuple(_card(row) for row in rows)


def _card(row: tuple[object, ...]) -> KnowledgeCard:
    return KnowledgeCard(
        str(row[0]),
        str(row[1]),
        str(row[2]),
        str(row[3]),
        str(row[4] or "org_standard"),
        str(row[5] or ""),
        _texts(row[6]),
        str(row[7] or ""),
        str(row[8] or "draft"),
        int(row[9] or 0),
        int(row[10] or 1),
        str(row[11] or "manual"),
        str(row[12] or ""),
        str(row[13] or ""),
        _when(row[14]),
    )


def _card_by_id(conn: Any, card_id: str) -> KnowledgeCard | None:
    row = conn.execute(
        """
        SELECT card_id, card_type, subject_id, title, scope, owner_user_id, point_ids, method_id,
               status, active_version_no, latest_version_no, origin, source_ref, created_by, created_at
        FROM knowledge_cards
        WHERE card_id = %s
        """,
        (card_id,),
    ).fetchone()
    return None if row is None else _card(row)


def _versions(conn: Any, card_id: str) -> tuple[CardVersion, ...]:
    rows = _all(
        conn,
        """
        SELECT card_id, version_no, title, sections_json, source_book, source_page, ocr_crop_file_id,
               confidence, uncertainty_reason, is_major_revision, review_status, created_by, created_at,
               approved_by, approved_at
        FROM knowledge_card_versions
        WHERE card_id = %s
        ORDER BY version_no
        """,
        (card_id,),
    )
    return tuple(_version_row(row) for row in rows)


def _version(conn: Any, card_id: str, version_no: int) -> CardVersion:
    for item in _versions(conn, card_id):
        if item.version_no == version_no:
            return item
    raise KnowledgeFault("not_found")


def _version_exists(conn: Any, card_id: str, version_no: int) -> bool:
    return _count(
        conn,
        "SELECT count(*) FROM knowledge_card_versions WHERE card_id = %s AND version_no = %s",
        (card_id, version_no),
    ) > 0


def _version_row(row: tuple[object, ...]) -> CardVersion:
    confidence = None if row[7] is None else float(row[7])
    return CardVersion(
        str(row[0]),
        int(row[1]),
        str(row[2]),
        _sections(row[3]),
        str(row[4] or ""),
        str(row[5] or ""),
        str(row[6] or ""),
        confidence,
        str(row[8] or ""),
        bool(row[9]),
        str(row[10] or "draft"),
        str(row[11] or ""),
        _when(row[12]),
        str(row[13] or ""),
        _when(row[14]),
    )


def _insert_card(conn: Any, card: KnowledgeCard) -> None:
    conn.execute(
        """
        INSERT INTO knowledge_cards (
            card_id, card_type, subject_id, title, scope, owner_user_id, point_ids, method_id, status,
            active_version_no, latest_version_no, origin, source_ref, created_by, created_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        _card_params(card),
    )


def _upsert_card(conn: Any, card: KnowledgeCard) -> None:
    conn.execute(
        """
        INSERT INTO knowledge_cards (
            card_id, card_type, subject_id, title, scope, owner_user_id, point_ids, method_id, status,
            active_version_no, latest_version_no, origin, source_ref, created_by, created_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (card_id) DO UPDATE SET
            card_type = EXCLUDED.card_type,
            subject_id = EXCLUDED.subject_id,
            title = EXCLUDED.title,
            scope = EXCLUDED.scope,
            owner_user_id = EXCLUDED.owner_user_id,
            point_ids = EXCLUDED.point_ids,
            method_id = EXCLUDED.method_id,
            status = EXCLUDED.status,
            active_version_no = EXCLUDED.active_version_no,
            latest_version_no = EXCLUDED.latest_version_no,
            origin = EXCLUDED.origin,
            source_ref = EXCLUDED.source_ref,
            updated_at = now()
        """,
        _card_params(card),
    )


def _card_params(card: KnowledgeCard) -> tuple[object, ...]:
    return (
        card.card_id,
        card.card_type,
        card.subject_id,
        card.title,
        card.scope,
        card.owner_user_id,
        list(card.point_ids),
        card.method_id,
        card.status,
        card.active_version_no,
        card.latest_version_no,
        card.origin,
        card.source_ref,
        card.created_by,
        card.created_at or _now(),
    )


def _insert_version(conn: Any, version: CardVersion) -> None:
    if _version_exists(conn, version.card_id, version.version_no):
        raise KnowledgeFault("duplicate")
    conn.execute(
        """
        INSERT INTO knowledge_card_versions (
            card_id, version_no, title, sections_json, source_book, source_page, ocr_crop_file_id,
            confidence, uncertainty_reason, review_status, is_major_revision, created_by, created_at,
            approved_by, approved_at
        )
        VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            version.card_id,
            version.version_no,
            version.title,
            json.dumps([{"heading": heading, "body": body} for heading, body in version.sections], ensure_ascii=False),
            version.source_book,
            version.source_page,
            version.ocr_crop_file_id,
            version.confidence,
            version.uncertainty_reason,
            version.review_status,
            version.is_major_revision,
            version.created_by,
            version.created_at or _now(),
            version.approved_by,
            version.approved_at or None,
        ),
    )


def _mark_review(conn: Any, card_id: str, version_no: int, review_status: str) -> None:
    conn.execute(
        """
        UPDATE knowledge_card_versions
        SET review_status = %s
        WHERE card_id = %s AND version_no = %s
        """,
        (review_status, card_id, version_no),
    )


def _snap(conn: Any) -> Snap:
    snap, _points, _methods, _nodes, _cards = _context(conn)
    return snap


def _context(
    conn: Any,
) -> tuple[Snap, dict[str, KnowledgePoint], dict[str, Method], dict[str, TextbookNode], dict[str, KnowledgeCard]]:
    points = tuple(_point(row) for row in _all(conn, _POINT_SQL))
    methods = tuple(_method(row) for row in _all(conn, _METHOD_SQL))
    nodes = _nodes(conn)
    lessons = _lesson_map(conn)
    cards = _cards(conn)
    exported = tuple(card for card in cards if card.scope == "org_standard")
    chosen = {card.card_id: _pack_version(conn, card) for card in exported}
    tag_point_rows = _all(
        conn,
        """
        SELECT question_version_id, point_id, role
        FROM question_knowledge_tags
        ORDER BY question_version_id, created_at, point_id
        """,
    )
    tag_method_rows = _all(
        conn,
        """
        SELECT question_version_id, method_id
        FROM question_method_tags
        ORDER BY question_version_id, created_at, method_id
        """,
    )
    point_links = tuple(QuestionKnowledge(str(row[0]), str(row[1]), str(row[2])) for row in tag_point_rows)
    method_links = tuple(QuestionMethod(str(row[0]), str(row[1])) for row in tag_method_rows)
    snap = Snap(
        tuple(point_row(row) for row in points),
        tuple(method_row(row) for row in methods),
        tuple(node_row(row) for row in nodes),
        lesson_rows(lessons),
        tuple(card_row(card, chosen.get(card.card_id)) for card in exported),
        tag_rows(point_links, method_links),
    )
    return (
        snap,
        {row.knowledge_point_id: row for row in points},
        {row.method_id: row for row in methods},
        {row.node_id: row for row in nodes},
        {row.card_id: row for row in cards},
    )


def _pack_version(conn: Any, card: KnowledgeCard) -> CardVersion | None:
    number = card.active_version_no if card.status == "approved" and card.active_version_no > 0 else card.latest_version_no
    if number <= 0:
        return None
    try:
        return _version(conn, card.card_id, number)
    except KnowledgeFault:
        return None


def _execute(conn: Any, commands: tuple[object, ...]) -> None:
    for command in commands:
        if isinstance(command, PointWrite):
            _replace_point(conn, command.point)
        elif isinstance(command, MethodWrite):
            _replace_method(conn, command.method)
        elif isinstance(command, NodeWrite):
            _put_node(conn, command.node)
            conn.execute("DELETE FROM textbook_lesson_points WHERE node_id = %s", (command.node.node_id,))
            for index, point_id in enumerate(command.point_ids):
                conn.execute(
                    """
                    INSERT INTO textbook_lesson_points (node_id, point_id, sort_order, created_at)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (command.node.node_id, point_id, index, _now()),
                )
        elif isinstance(command, CardWrite):
            _upsert_card(conn, command.card)
            _insert_version(conn, command.version)
        elif isinstance(command, TagWrite):
            _replace_tags(conn, command)


def _replace_point(conn: Any, point: KnowledgePoint) -> None:
    conn.execute(
        """
        INSERT INTO knowledge_points (
            point_id, subject_id, grade_band, name, parent_id, prerequisite_ids, created_at, chapter_name,
            status, current_version, merged_into_id
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (point_id) DO UPDATE SET
            subject_id = EXCLUDED.subject_id,
            grade_band = EXCLUDED.grade_band,
            name = EXCLUDED.name,
            parent_id = EXCLUDED.parent_id,
            prerequisite_ids = EXCLUDED.prerequisite_ids,
            chapter_name = EXCLUDED.chapter_name,
            status = EXCLUDED.status,
            current_version = EXCLUDED.current_version,
            merged_into_id = EXCLUDED.merged_into_id,
            updated_at = now()
        """,
        (
            point.knowledge_point_id,
            point.subject_id,
            point.grade_band,
            point.display_name,
            point.parent_id,
            list(point.prerequisite_ids),
            _now(),
            point.chapter_name,
            point.status,
            point.current_version,
            point.merged_into_id,
        ),
    )


def _replace_method(conn: Any, method: Method) -> None:
    conn.execute(
        """
        INSERT INTO knowledge_methods (
            method_id, subject_id, display_name, created_at, status, current_version, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (method_id) DO UPDATE SET
            subject_id = EXCLUDED.subject_id,
            display_name = EXCLUDED.display_name,
            status = EXCLUDED.status,
            current_version = EXCLUDED.current_version,
            updated_at = EXCLUDED.updated_at
        """,
        (method.method_id, method.subject_id, method.display_name, _now(), method.status, method.current_version, _now()),
    )


def _replace_tags(conn: Any, command: TagWrite) -> None:
    conn.execute("DELETE FROM question_knowledge_tags WHERE question_version_id = %s", (command.question_version_id,))
    for index, point_id in enumerate(command.point_ids):
        conn.execute(
            """
            INSERT INTO question_knowledge_tags (question_version_id, point_id, created_at, role)
            VALUES (%s, %s, %s, %s)
            """,
            (command.question_version_id, point_id, _now(), "primary" if index == 0 else "support"),
        )
    conn.execute("DELETE FROM question_method_tags WHERE question_version_id = %s", (command.question_version_id,))
    for method_id in command.method_ids:
        conn.execute(
            """
            INSERT INTO question_method_tags (question_version_id, method_id, created_at)
            VALUES (%s, %s, %s)
            """,
            (command.question_version_id, method_id, _now()),
        )
