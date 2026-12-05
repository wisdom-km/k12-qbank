"""PostgreSQL knowledge catalog. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, TypeVar

from backend.knowledge.memory import MemoryKnowledgePoints, MemoryMethods, MemoryTagger
from backend.knowledge.models import KnowledgeFault, KnowledgePoint, Method, QuestionKnowledge, QuestionMethod
from backend.knowledge.ports import CatalogReader

T = TypeVar("T")


class PgKnowledgePoints:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def insert(self, point: KnowledgePoint) -> None:
        _refuse_blank(point.knowledge_point_id, point.subject_id, point.display_name)
        if self.by_id(point.knowledge_point_id) is not None:
            raise KnowledgeFault("duplicate")
        self._write(_INSERT_POINT, _point_params(point))

    def rename(self, knowledge_point_id: str, display_name: str, chapter_name: str) -> None:
        current = self.by_id(knowledge_point_id)
        if current is None:
            raise KnowledgeFault("not_found")
        _refuse_blank(display_name)
        self._write(
            """
            UPDATE knowledge_points
            SET name = %s, chapter_name = %s
            WHERE point_id = %s
            """,
            (display_name, chapter_name, knowledge_point_id),
        )

    def remove(self, knowledge_point_id: str) -> None:
        if self.by_id(knowledge_point_id) is None:
            raise KnowledgeFault("not_found")
        cited = _scalar(
            self._pool,
            "SELECT count(*) FROM question_knowledge_tags WHERE point_id = %s",
            (knowledge_point_id,),
        )
        if cited:
            raise KnowledgeFault("referenced")
        self._write("DELETE FROM knowledge_points WHERE point_id = %s", (knowledge_point_id,))

    def by_id(self, knowledge_point_id: str) -> KnowledgePoint | None:
        row = _one(
            self._pool,
            """
            SELECT point_id, subject_id, name, chapter_name, grade_band, parent_id, prerequisite_ids
            FROM knowledge_points
            WHERE point_id = %s
            """,
            (knowledge_point_id,),
        )
        return None if row is None else _point(row)

    def list_points(self, subject_id: str = "", grade_band: str = "") -> tuple[KnowledgePoint, ...]:
        rows = _many(
            self._pool,
            """
            SELECT point_id, subject_id, name, chapter_name, grade_band, parent_id, prerequisite_ids
            FROM knowledge_points
            WHERE (%s = '' OR subject_id = %s)
              AND (%s = '' OR grade_band = %s)
            ORDER BY point_id
            """,
            (subject_id, subject_id, grade_band, grade_band),
        )
        return tuple(_point(row) for row in rows)

    def save(self, point: KnowledgePoint) -> None:
        _refuse_blank(point.knowledge_point_id, point.subject_id, point.display_name)
        if point.grade_band not in {"primary", "junior", "senior"}:
            raise KnowledgeFault("invalid")
        self._write(
            """
            INSERT INTO knowledge_points (
                point_id, subject_id, grade_band, name, parent_id, prerequisite_ids, created_at, chapter_name
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (point_id) DO UPDATE SET
                subject_id = EXCLUDED.subject_id,
                grade_band = EXCLUDED.grade_band,
                name = EXCLUDED.name,
                parent_id = EXCLUDED.parent_id,
                prerequisite_ids = EXCLUDED.prerequisite_ids,
                chapter_name = EXCLUDED.chapter_name
            """,
            _point_params(point),
        )

    def _write(self, statement: str, params: tuple[object, ...]) -> None:
        _run(self._pool, lambda conn: conn.execute(statement, params))


class PgMethods:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def insert(self, method: Method) -> None:
        _refuse_blank(method.method_id, method.subject_id, method.display_name)
        if self.by_id(method.method_id) is not None:
            raise KnowledgeFault("duplicate")
        self._write(
            """
            INSERT INTO knowledge_methods (method_id, subject_id, display_name, created_at)
            VALUES (%s, %s, %s, %s)
            """,
            (method.method_id, method.subject_id, method.display_name, _now()),
        )

    def rename(self, method_id: str, display_name: str) -> None:
        if self.by_id(method_id) is None:
            raise KnowledgeFault("not_found")
        _refuse_blank(display_name)
        self._write(
            "UPDATE knowledge_methods SET display_name = %s WHERE method_id = %s",
            (display_name, method_id),
        )

    def remove(self, method_id: str) -> None:
        if self.by_id(method_id) is None:
            raise KnowledgeFault("not_found")
        cited = _scalar(
            self._pool,
            "SELECT count(*) FROM question_method_tags WHERE method_id = %s",
            (method_id,),
        )
        if cited:
            raise KnowledgeFault("referenced")
        self._write("DELETE FROM knowledge_methods WHERE method_id = %s", (method_id,))

    def by_id(self, method_id: str) -> Method | None:
        row = _one(
            self._pool,
            "SELECT method_id, subject_id, display_name FROM knowledge_methods WHERE method_id = %s",
            (method_id,),
        )
        if row is None:
            return None
        return Method(str(row[0]), str(row[1]), str(row[2]))

    def list_methods(self) -> tuple[Method, ...]:
        rows = _many(
            self._pool,
            "SELECT method_id, subject_id, display_name FROM knowledge_methods ORDER BY method_id",
            (),
        )
        return tuple(Method(str(row[0]), str(row[1]), str(row[2])) for row in rows)

    def _write(self, statement: str, params: tuple[object, ...]) -> None:
        _run(self._pool, lambda conn: conn.execute(statement, params))


class PgQuestionTagger:
    """Same refusal rules as the memory tagger. Rows stay in PostgreSQL."""

    def __init__(self, pool: object, points: PgKnowledgePoints, methods: PgMethods, catalog: CatalogReader) -> None:
        self._pool = pool
        self._points = points
        self._methods = methods
        self._catalog = catalog

    def tag_point(self, link: QuestionKnowledge) -> None:
        self._rules().tag_point(link)
        _run(
            self._pool,
            lambda conn: conn.execute(
                """
                INSERT INTO question_knowledge_tags (question_version_id, point_id, created_at, role)
                VALUES (%s, %s, %s, %s)
                """,
                (link.question_version_id, link.knowledge_point_id, _now(), link.role),
            ),
        )

    def tag_method(self, link: QuestionMethod) -> None:
        self._rules().tag_method(link)
        _run(
            self._pool,
            lambda conn: conn.execute(
                """
                INSERT INTO question_method_tags (question_version_id, method_id, created_at)
                VALUES (%s, %s, %s)
                """,
                (link.question_version_id, link.method_id, _now()),
            ),
        )

    def points_on(self, question_version_id: str) -> tuple[QuestionKnowledge, ...]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id, point_id, role
            FROM question_knowledge_tags
            WHERE question_version_id = %s
            ORDER BY created_at, point_id
            """,
            (question_version_id,),
        )
        return tuple(QuestionKnowledge(str(row[0]), str(row[1]), str(row[2])) for row in rows)

    def methods_on(self, question_version_id: str) -> tuple[QuestionMethod, ...]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id, method_id
            FROM question_method_tags
            WHERE question_version_id = %s
            ORDER BY created_at, method_id
            """,
            (question_version_id,),
        )
        return tuple(QuestionMethod(str(row[0]), str(row[1])) for row in rows)

    def versions_for_point(self, knowledge_point_id: str) -> tuple[str, ...]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id
            FROM question_knowledge_tags
            WHERE point_id = %s
            ORDER BY created_at, question_version_id
            """,
            (knowledge_point_id,),
        )
        seen: list[str] = []
        for row in rows:
            version = str(row[0])
            if version not in seen:
                seen.append(version)
        return tuple(seen)

    def force_points(self, question_version_id: str, point_ids: tuple[str, ...], subject_id: str) -> None:
        cleaned: list[str] = []
        for point_id in point_ids:
            point = self._points.by_id(point_id)
            if point is None:
                raise KnowledgeFault("not_found")
            if subject_id and point.subject_id != subject_id:
                raise KnowledgeFault("subject_mismatch")
            if point_id not in cleaned:
                cleaned.append(point_id)

        def work(conn: Any) -> None:
            conn.execute(
                "DELETE FROM question_knowledge_tags WHERE question_version_id = %s",
                (question_version_id,),
            )
            for index, point_id in enumerate(cleaned):
                conn.execute(
                    """
                    INSERT INTO question_knowledge_tags (question_version_id, point_id, created_at, role)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (question_version_id, point_id, _now(), "primary" if index == 0 else "support"),
                )

        _run(self._pool, work)

    def _rules(self) -> MemoryTagger:
        points = MemoryKnowledgePoints()
        for point in self._points.list_points():
            points.insert(point)
        methods = MemoryMethods()
        for method in self._methods.list_methods():
            methods.insert(method)
        tagger = MemoryTagger(points, methods, self._catalog)
        tagger._point_links.extend(self._all_points())
        tagger._method_links.extend(self._all_methods())
        return tagger

    def _all_points(self) -> tuple[QuestionKnowledge, ...]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id, point_id, role
            FROM question_knowledge_tags
            ORDER BY created_at, question_version_id, point_id
            """,
            (),
        )
        return tuple(QuestionKnowledge(str(row[0]), str(row[1]), str(row[2])) for row in rows)

    def _all_methods(self) -> tuple[QuestionMethod, ...]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id, method_id
            FROM question_method_tags
            ORDER BY created_at, question_version_id, method_id
            """,
            (),
        )
        return tuple(QuestionMethod(str(row[0]), str(row[1])) for row in rows)


_INSERT_POINT = """
INSERT INTO knowledge_points (
    point_id, subject_id, grade_band, name, parent_id, prerequisite_ids, created_at, chapter_name
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""


def _point_params(point: KnowledgePoint) -> tuple[object, ...]:
    return (
        point.knowledge_point_id,
        point.subject_id,
        point.grade_band or "junior",
        point.display_name,
        point.parent_id,
        list(point.prerequisite_ids),
        _now(),
        point.chapter_name,
    )


def _point(row: tuple[object, ...]) -> KnowledgePoint:
    raw = row[6]
    if raw is None:
        priors: tuple[str, ...] = ()
    elif isinstance(raw, (list, tuple)):
        priors = tuple(str(item) for item in raw)
    else:
        priors = ()
    return KnowledgePoint(
        str(row[0]),
        str(row[1]),
        str(row[2]),
        str(row[3] or ""),
        str(row[4] or "junior"),
        str(row[5] or ""),
        priors,
    )


def _refuse_blank(*values: str) -> None:
    if any(value.strip() == "" for value in values):
        raise KnowledgeFault("invalid")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)


def _one(pool: object, statement: str, params: tuple[object, ...]) -> tuple[object, ...] | None:
    def work(conn: Any) -> tuple[object, ...] | None:
        return conn.execute(statement, params).fetchone()

    return _run(pool, work)


def _many(pool: object, statement: str, params: tuple[object, ...]) -> tuple[tuple[object, ...], ...]:
    def work(conn: Any) -> tuple[tuple[object, ...], ...]:
        return tuple(conn.execute(statement, params).fetchall())

    return _run(pool, work)


def _scalar(pool: object, statement: str, params: tuple[object, ...]) -> int:
    row = _one(pool, statement, params)
    if row is None:
        return 0
    return int(row[0])
