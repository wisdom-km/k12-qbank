"""PostgreSQL knowledge catalog. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, TypeVar

from backend.kernel.abilities import ability_known
from backend.knowledge.memory import MemoryKnowledgePoints, MemoryMethods, MemoryTagger
from backend.knowledge.models import KnowledgeFault, KnowledgePoint, Method, QuestionKnowledge, QuestionMethod
from backend.knowledge.ports import CatalogReader
from backend.knowledge.rules import assert_point_graph

T = TypeVar("T")


class PgKnowledgePoints:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def insert(self, point: KnowledgePoint) -> None:
        _refuse_blank(point.knowledge_point_id, point.subject_id, point.display_name)
        if self.by_id(point.knowledge_point_id) is not None:
            raise KnowledgeFault("duplicate")
        assert_point_graph(self.list_points(), point)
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
        linked = _scalar(
            self._pool,
            """
            SELECT count(*) FROM knowledge_points
            WHERE point_id <> %s AND (parent_id = %s OR %s = ANY(prerequisite_ids))
            """,
            (knowledge_point_id, knowledge_point_id, knowledge_point_id),
        )
        if cited or linked:
            raise KnowledgeFault("referenced")
        self._write("DELETE FROM knowledge_points WHERE point_id = %s", (knowledge_point_id,))

    def by_id(self, knowledge_point_id: str) -> KnowledgePoint | None:
        row = _one(
            self._pool,
            """
            SELECT point_id, subject_id, name, chapter_name, grade_band, parent_id, prerequisite_ids,
                   status, current_version, merged_into_id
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
            SELECT point_id, subject_id, name, chapter_name, grade_band, parent_id, prerequisite_ids,
                   status, current_version, merged_into_id
            FROM knowledge_points
            WHERE (%s = '' OR subject_id = %s)
              AND (%s = '' OR grade_band = %s)
            ORDER BY point_id
            """,
            (subject_id, subject_id, grade_band, grade_band),
        )
        return tuple(_point(row) for row in rows)

    def save(self, point: KnowledgePoint) -> None:
        current = self.by_id(point.knowledge_point_id)
        stored = _kept_point(current, point)
        assert_point_graph(self.list_points(), stored)
        self._write(_UPSERT_POINT, _point_params(stored))

    def replace_point(self, point: KnowledgePoint) -> None:
        _refuse_blank(point.knowledge_point_id, point.subject_id, point.display_name)
        if point.grade_band not in {"primary", "junior", "senior"}:
            raise KnowledgeFault("invalid")
        assert_point_graph(self.list_points(), point)
        self._write(_REPLACE_POINT, _point_params(point))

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
            INSERT INTO knowledge_methods (
                method_id, subject_id, display_name, created_at, status, current_version
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                method.method_id,
                method.subject_id,
                method.display_name,
                _now(),
                method.status,
                method.current_version,
            ),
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
            """
            SELECT method_id, subject_id, display_name, status, current_version
            FROM knowledge_methods WHERE method_id = %s
            """,
            (method_id,),
        )
        return None if row is None else _method(row)

    def list_methods(self, subject_id: str = "") -> tuple[Method, ...]:
        rows = _many(
            self._pool,
            """
            SELECT method_id, subject_id, display_name, status, current_version
            FROM knowledge_methods
            WHERE (%s = '' OR subject_id = %s)
            ORDER BY method_id
            """,
            (subject_id, subject_id),
        )
        return tuple(_method(row) for row in rows)

    def save(self, method: Method) -> Method:
        _refuse_blank(method.method_id, method.subject_id, method.display_name)
        current = self.by_id(method.method_id)
        if current is None:
            self.insert(method)
            return method
        stored = replace(current, subject_id=method.subject_id, display_name=method.display_name)
        self._write(
            """
            UPDATE knowledge_methods
            SET subject_id = %s, display_name = %s, updated_at = %s
            WHERE method_id = %s
            """,
            (stored.subject_id, stored.display_name, _now(), stored.method_id),
        )
        return stored

    def replace_method(self, method: Method) -> None:
        _refuse_blank(method.method_id, method.subject_id, method.display_name)
        if method.status not in {"draft", "approved", "retired"}:
            raise KnowledgeFault("invalid")
        self._write(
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
            (
                method.method_id,
                method.subject_id,
                method.display_name,
                _now(),
                method.status,
                method.current_version,
                _now(),
            ),
        )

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

    def points_on_many(self, question_version_ids: Sequence[str]) -> dict[str, tuple[QuestionKnowledge, ...]]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id, point_id, role
            FROM question_knowledge_tags
            WHERE question_version_id = ANY(%s)
            ORDER BY created_at, point_id
            """,
            (list(question_version_ids),),
        )
        found: dict[str, tuple[QuestionKnowledge, ...]] = {}
        for row in rows:
            link = QuestionKnowledge(str(row[0]), str(row[1]), str(row[2]))
            found[link.question_version_id] = (*found.get(link.question_version_id, ()), link)
        return found

    def methods_on_many(self, question_version_ids: Sequence[str]) -> dict[str, tuple[QuestionMethod, ...]]:
        rows = _many(
            self._pool,
            """
            SELECT question_version_id, method_id
            FROM question_method_tags
            WHERE question_version_id = ANY(%s)
            ORDER BY created_at, method_id
            """,
            (list(question_version_ids),),
        )
        found: dict[str, tuple[QuestionMethod, ...]] = {}
        for row in rows:
            link = QuestionMethod(str(row[0]), str(row[1]))
            found[link.question_version_id] = (*found.get(link.question_version_id, ()), link)
        return found

    def ability_on_many(self, question_version_ids: Sequence[str]) -> dict[str, str]:
        rows = _many(
            self._pool,
            "SELECT question_version_id, ability_key FROM question_ability_tags WHERE question_version_id = ANY(%s)",
            (list(question_version_ids),),
        )
        return {str(row[0]): str(row[1]) for row in rows}

    def set_ability(self, question_version_id: str, subject_id: str, ability_key: str) -> None:
        if not ability_key:
            _run(
                self._pool,
                lambda conn: conn.execute(
                    "DELETE FROM question_ability_tags WHERE question_version_id = %s", (question_version_id,)
                ),
            )
            return
        if not ability_known(subject_id, ability_key):
            raise KnowledgeFault("validation_failed")
        _run(
            self._pool,
            lambda conn: conn.execute(
                """
                INSERT INTO question_ability_tags (question_version_id, subject_id, ability_key, created_at)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (question_version_id) DO UPDATE
                SET subject_id = EXCLUDED.subject_id, ability_key = EXCLUDED.ability_key, created_at = EXCLUDED.created_at
                """,
                (question_version_id, subject_id, ability_key, _now()),
            ),
        )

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

    def force_methods(self, question_version_id: str, method_ids: tuple[str, ...]) -> None:
        cleaned: list[str] = []
        for method_id in method_ids:
            if self._methods.by_id(method_id) is None:
                raise KnowledgeFault("not_found")
            if method_id not in cleaned:
                cleaned.append(method_id)

        def work(conn: Any) -> None:
            conn.execute(
                "DELETE FROM question_method_tags WHERE question_version_id = %s",
                (question_version_id,),
            )
            for method_id in cleaned:
                conn.execute(
                    """
                    INSERT INTO question_method_tags (question_version_id, method_id, created_at)
                    VALUES (%s, %s, %s)
                    """,
                    (question_version_id, method_id, _now()),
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
    point_id, subject_id, grade_band, name, parent_id, prerequisite_ids, created_at, chapter_name,
    status, current_version, merged_into_id
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

_UPSERT_POINT = _INSERT_POINT + """
ON CONFLICT (point_id) DO UPDATE SET
    subject_id = EXCLUDED.subject_id,
    grade_band = EXCLUDED.grade_band,
    name = EXCLUDED.name,
    parent_id = EXCLUDED.parent_id,
    prerequisite_ids = EXCLUDED.prerequisite_ids,
    chapter_name = EXCLUDED.chapter_name
"""

_REPLACE_POINT = _INSERT_POINT + """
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
        point.status,
        point.current_version,
        point.merged_into_id,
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
        str(row[7] or "approved") if len(row) > 7 else "approved",
        int(row[8]) if len(row) > 8 and row[8] is not None else 1,
        str(row[9] or "") if len(row) > 9 else "",
    )


def _method(row: tuple[object, ...]) -> Method:
    return Method(
        str(row[0]),
        str(row[1]),
        str(row[2]),
        str(row[3] or "approved") if len(row) > 3 else "approved",
        int(row[4]) if len(row) > 4 and row[4] is not None else 1,
    )


def _kept_point(current: KnowledgePoint | None, point: KnowledgePoint) -> KnowledgePoint:
    _refuse_blank(point.knowledge_point_id, point.subject_id, point.display_name)
    if point.grade_band not in {"primary", "junior", "senior"}:
        raise KnowledgeFault("invalid")
    if current is None:
        return point
    return replace(
        point,
        status=current.status,
        current_version=current.current_version,
        merged_into_id=current.merged_into_id,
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
