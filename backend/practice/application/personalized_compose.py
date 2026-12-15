"""Read-only personalized paper drafts. This module opens no paper and writes nothing."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from backend.catalog.api import issuable_snapshot
from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit

MODES = frozenset({"shared", "personalized", "mixed"})
DIFFICULTIES = frozenset({"basic", "medium", "hard"})
_PRIORITY = frozenset({"pending_correction", "reopened", "needs_consolidation", "pending_verification"})
_NO_EVIDENCE = "暂无已确认作答证据，按通用均衡候选推荐"
_WEAK_POINT = "针对薄弱知识点："
_WEAK_METHOD = "针对薄弱方法："
_CLASS_POINT = "班级共性薄弱知识点："
_CLASS_METHOD = "班级共性薄弱方法："
_GENERAL = "同类已核准新题不足，按通用均衡候选补齐"
_LOCKED_COMMON = "教师锁定的共同题"
_LOCKED_PERSONAL = "教师锁定的个性题"


@dataclass(frozen=True)
class _Meta:
    stem: str
    question_type: str
    difficulty: str
    points: tuple[str, ...]
    methods: tuple[str, ...]


def preview_personalized(
    *,
    actor_id: str,
    auth: object,
    approvals: object,
    publications: object,
    mistakes: object,
    decisions: object,
    tagger: object | None,
    points: object | None,
    methods: object | None,
    student_ids: Sequence[str],
    subject_id: str,
    mode: str,
    total_per_student: int,
    common_count: int | None,
    common_ratio: float | None,
    point_ids: Sequence[str],
    method_ids: Sequence[str],
    difficulties: Sequence[str],
    question_types: Sequence[str],
    locked_common_ids: Sequence[str],
    locked_student_items: Mapping[str, Sequence[str]],
    exclude_question_ids: Sequence[str],
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    """Build one draft per student. A refusal writes no paper."""
    started = time.perf_counter()
    students = _students(student_ids)
    if isinstance(students, Err):
        return _refuse(logger, request_id, started, students)
    subject = str(subject_id).strip()
    if not subject:
        return _refuse(logger, request_id, started, Err("validation_failed", "subject_id 不能为空"))
    chosen = str(mode).strip()
    if chosen not in MODES:
        return _refuse(logger, request_id, started, Err("validation_failed", "组题模式必须是整班同卷、共同加个性或完全个性"))
    if isinstance(total_per_student, bool) or not isinstance(total_per_student, int) or not 1 <= total_per_student <= 50:
        return _refuse(logger, request_id, started, Err("validation_failed", "每生题数必须在 1 到 50 之间"))
    for student_id in students:
        if not auth.allow(actor_id, student_id, subject):  # type: ignore[attr-defined]
            return _refuse(
                logger,
                request_id,
                started,
                Err("unauthorized", "this teacher cannot issue for that student and subject"),
            )
    planned = _planned(chosen, total_per_student, common_count, common_ratio)
    if isinstance(planned, Err):
        return _refuse(logger, request_id, started, planned)
    filters = _filters(point_ids, method_ids, difficulties, question_types, exclude_question_ids)
    if isinstance(filters, Err):
        return _refuse(logger, request_id, started, filters)
    point_filter, method_filter, difficulty_filter, type_filter, excluded = filters
    catalog = _catalog(approvals, publications, tagger, subject)
    if isinstance(catalog, Err):
        return _refuse(logger, request_id, started, catalog)
    locked_common = _clean_ids(locked_common_ids)
    if isinstance(locked_common, Err):
        return _refuse(logger, request_id, started, locked_common)
    locked_personal = _locked_personal(students, locked_student_items)
    if isinstance(locked_personal, Err):
        return _refuse(logger, request_id, started, locked_personal)
    refused = _locks_fit(
        chosen, planned, total_per_student, locked_common, locked_personal, excluded, catalog, subject, publications, approvals
    )
    if refused is not None:
        return _refuse(logger, request_id, started, refused)
    pool = [
        version_id
        for version_id, meta in catalog.items()
        if version_id not in excluded and _matches(meta, point_filter, method_filter, difficulty_filter, type_filter)
    ]
    evidence = _evidence(students, subject, mistakes, decisions, tagger)
    common_ids, common_reasons, common_locked = _common_ids(
        pool, catalog, planned, locked_common, locked_personal, evidence, points, methods
    )
    personal_target = _personal_target(planned, total_per_student, chosen)
    drafts = []
    for student_id in students:
        personal_ids, personal_reasons, personal_locked, personal_gap = _personal_ids(
            pool,
            catalog,
            personal_target,
            common_ids,
            locked_personal.get(student_id, ()),
            evidence.get(student_id),
            points,
            methods,
        )
        items = _join(common_ids, common_reasons, common_locked, personal_ids, personal_reasons, personal_locked, catalog)
        gaps = []
        missing_common = 0 if chosen == "personalized" else max(0, planned - len(common_ids))
        if missing_common > 0:
            gaps.append({"slot_kind": "common", "missing_count": missing_common, "reason": "共同题的已核准候选不足"})
        if personal_gap > 0:
            gaps.append({"slot_kind": "personalized", "missing_count": personal_gap, "reason": "该生个性题的已核准候选不足"})
        drafts.append(
            {
                "student_id": student_id,
                "items": items,
                "common_count": sum(1 for row in items if row["slot_kind"] == "common"),
                "personalized_count": sum(1 for row in items if row["slot_kind"] == "personalized"),
                "requested_total": total_per_student,
                "actual_total": len(items),
                "gaps": gaps,
            }
        )
    untagged = sum(1 for version_id in pool if not catalog[version_id].points and not catalog[version_id].methods)
    hint = ""
    if untagged:
        hint = "有 " + str(untagged) + " 道题没有知识点或方法标注，只作为通用候选，没有伪造标签"
    emit(
        logger,
        level="INFO",
        event="personalized_preview",
        request_id=request_id,
        module="practice.compose",
        outcome=str(len(students)),
        started=started,
    )
    shown = _pool_cards(pool, locked_common, locked_personal, catalog)
    return Ok(
        {
            "mode": chosen,
            "subject_id": subject,
            "common_count": planned if chosen != "personalized" else 0,
            "total_per_student": total_per_student,
            "common_items": [row for row in drafts[0]["items"] if row["slot_kind"] == "common"] if drafts else [],
            "drafts": drafts,
            "candidate_pool": shown,
            "summary": {
                "student_count": len(students),
                "common_count": planned if chosen != "personalized" else 0,
                "requested_total": total_per_student,
                "untagged_candidate_count": untagged,
                "untagged_hint": hint,
            },
        }
    )


def _personal_target(planned_common: int, total: int, mode: str) -> int:
    if mode == "shared":
        return 0
    if mode == "personalized":
        return total
    return total - planned_common


def _students(values: Sequence[str]) -> tuple[str, ...] | Err:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw).strip()
        if not value:
            return Err("validation_failed", "student_id 不能为空")
        if value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
    if not cleaned or len(cleaned) > 100:
        return Err("validation_failed", "学生数量必须在 1 到 100 之间")
    return tuple(cleaned)


def _planned(mode: str, total: int, common_count: int | None, common_ratio: float | None) -> int | Err:
    if mode == "shared":
        return total
    if mode == "personalized":
        return 0
    if common_count is None and common_ratio is None:
        return Err("validation_failed", "共同题数量或比例至少填一项")
    if common_count is not None:
        if isinstance(common_count, bool) or not isinstance(common_count, int) or common_count < 0:
            return Err("validation_failed", "共同题数量不能为负")
        return min(common_count, total)
    if isinstance(common_ratio, bool) or not isinstance(common_ratio, (int, float)):
        return Err("validation_failed", "共同题比例必须在 0 到 1 之间")
    ratio = float(common_ratio)
    if ratio < 0 or ratio > 1:
        return Err("validation_failed", "共同题比例必须在 0 到 1 之间")
    return min(total, max(0, int(total * ratio + 0.5)))


def _filters(
    point_ids: Sequence[str],
    method_ids: Sequence[str],
    difficulties: Sequence[str],
    question_types: Sequence[str],
    exclude_question_ids: Sequence[str],
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...], set[str]] | Err:
    difficulty = tuple(dict.fromkeys(str(item).strip() for item in difficulties if str(item).strip()))
    if any(item not in DIFFICULTIES for item in difficulty):
        return Err("validation_failed", "难度只能是基础、中等或拔高")
    return (
        tuple(dict.fromkeys(str(item).strip() for item in point_ids if str(item).strip())),
        tuple(dict.fromkeys(str(item).strip() for item in method_ids if str(item).strip())),
        difficulty,
        tuple(dict.fromkeys(str(item).strip() for item in question_types if str(item).strip())),
        {str(item).strip() for item in exclude_question_ids if str(item).strip()},
    )


def _clean_ids(values: Sequence[str]) -> tuple[str, ...] | Err:
    cleaned = [str(item).strip() for item in values if str(item).strip()]
    if len(cleaned) != len(set(cleaned)):
        return Err("validation_failed", "锁定的共同题重复")
    return tuple(cleaned)


def _locked_personal(
    students: tuple[str, ...],
    raw: Mapping[str, Sequence[str]],
) -> dict[str, tuple[str, ...]] | Err:
    found: dict[str, tuple[str, ...]] = {}
    allowed = set(students)
    for key, values in raw.items():
        student_id = str(key).strip()
        if student_id not in allowed:
            return Err("validation_failed", "锁定个性题的学生不在本次名单中")
        cleaned = [str(item).strip() for item in values if str(item).strip()]
        if len(cleaned) != len(set(cleaned)):
            return Err("validation_failed", "锁定的个性题重复")
        if cleaned:
            found[student_id] = tuple(cleaned)
    return found


def _locks_fit(
    mode: str,
    planned: int,
    total: int,
    locked_common: tuple[str, ...],
    locked_personal: dict[str, tuple[str, ...]],
    excluded: set[str],
    catalog: dict[str, _Meta],
    subject_id: str,
    publications: object,
    approvals: object,
) -> Err | None:
    if mode == "personalized" and locked_common:
        return Err("validation_failed", "完全个性模式不能锁定共同题")
    if mode == "shared" and locked_personal:
        return Err("validation_failed", "整班同卷不能锁定个性题")
    common_limit = 0 if mode == "personalized" else planned
    if len(locked_common) > common_limit:
        return Err("validation_failed", "锁定的共同题超过共同题数量")
    personal_limit = _personal_target(planned, total, mode)
    for version_id in locked_common:
        refused = _must_be_legal(version_id, excluded, catalog, subject_id, publications, approvals)
        if refused is not None:
            return refused
    common_set = set(locked_common)
    for values in locked_personal.values():
        if len(values) > personal_limit:
            return Err("validation_failed", "锁定的个性题超过个性题数量")
        if set(values) & common_set:
            return Err("validation_failed", "锁定的个性题与共同题重复")
        for version_id in values:
            refused = _must_be_legal(version_id, excluded, catalog, subject_id, publications, approvals)
            if refused is not None:
                return refused
    return None


def _must_be_legal(
    version_id: str,
    excluded: set[str],
    catalog: dict[str, _Meta],
    subject_id: str,
    publications: object,
    approvals: object,
) -> Err | None:
    if version_id in excluded:
        return Err("validation_failed", "锁定题在排除名单中")
    if version_id in catalog:
        return None
    snapshot = approvals.read_snapshot(version_id)  # type: ignore[attr-defined]
    return _illegal(snapshot, subject_id, publications) or Err("not_found", "the question version does not exist")


def _illegal(snapshot: object | None, subject_id: str, publications: object) -> Err | None:
    ready = issuable_snapshot(snapshot)  # type: ignore[arg-type]
    if isinstance(ready, Err):
        return ready
    if ready.subject_id != subject_id:
        return Err("subject_mismatch", "the requested subject does not match the catalog record")
    if not ready.item_order:
        return Err("not_frozen", "the paper has no item order")
    active = publications.active_of(ready.question_version_id, ready.answer_version_id)  # type: ignore[attr-defined]
    if active is None:
        return Err("no_active_publication", "the question version and the answer version have no active publication")
    return None


def _catalog(
    approvals: object,
    publications: object,
    tagger: object | None,
    subject_id: str,
) -> dict[str, _Meta] | Err:
    listed = getattr(approvals, "list_snapshots", None)
    if listed is None:
        return Err("store_failed", "the store failed")
    found: dict[str, _Meta] = {}
    for snapshot in listed():
        if _illegal(snapshot, subject_id, publications) is not None:
            continue
        version_id = str(snapshot.question_version_id)
        found[version_id] = _Meta(
            stem=str(getattr(snapshot, "stem", "") or ""),
            question_type=str(getattr(snapshot, "type", "") or ""),
            difficulty=str(getattr(snapshot, "difficulty", "") or ""),
            points=_links(tagger, "points_on", version_id, "knowledge_point_id"),
            methods=_links(tagger, "methods_on", version_id, "method_id"),
        )
    return found


def _links(tagger: object | None, method_name: str, version_id: str, field: str) -> tuple[str, ...]:
    if tagger is None:
        return ()
    reader = getattr(tagger, method_name, None)
    if reader is None:
        return ()
    return tuple(str(getattr(link, field)) for link in reader(version_id) if str(getattr(link, field, "") or ""))


def _matches(meta: _Meta, points: tuple[str, ...], methods: tuple[str, ...], difficulties: tuple[str, ...], types: tuple[str, ...]) -> bool:
    if points and not set(meta.points) & set(points):
        return False
    if methods and not set(meta.methods) & set(methods):
        return False
    if difficulties and meta.difficulty not in difficulties:
        return False
    if types and meta.question_type not in types:
        return False
    return True


def _evidence(
    students: tuple[str, ...],
    subject_id: str,
    mistakes: object,
    decisions: object,
    tagger: object | None,
) -> dict[str, dict[str, object]]:
    wanted = set(students)
    found: dict[str, dict[str, object]] = {}
    rows = mistakes.all_records()  # type: ignore[attr-defined]
    for row in rows:
        student_id = str(row.student_id)
        if student_id not in wanted or str(row.subject_id) != subject_id:
            continue
        if str(row.lifecycle_status) == "invalidated" or _paused(decisions, row):
            continue
        weight = 3 if str(row.lifecycle_status) in _PRIORITY else 1
        bucket = found.setdefault(student_id, {"points": {}, "methods": {}, "sources": set()})
        points = bucket["points"]
        methods = bucket["methods"]
        sources = bucket["sources"]
        assert isinstance(points, dict) and isinstance(methods, dict) and isinstance(sources, set)
        sources.add(str(row.source_question_version_id))
        for point_id in _links(tagger, "points_on", str(row.source_question_version_id), "knowledge_point_id"):
            points[point_id] = int(points.get(point_id, 0)) + weight
        attributed = str(getattr(row, "attributed_point_id", "") or "")
        if attributed:
            points[attributed] = int(points.get(attributed, 0)) + weight
        for method_id in _links(tagger, "methods_on", str(row.source_question_version_id), "method_id"):
            methods[method_id] = int(methods.get(method_id, 0)) + weight
        attributed_method = str(getattr(row, "attributed_method_id", "") or "")
        if attributed_method:
            methods[attributed_method] = int(methods.get(attributed_method, 0)) + weight
    return found


def _paused(decisions: object, row: object) -> bool:
    current = decisions.current(row.source_paper_id, row.source_order_no)  # type: ignore[attr-defined]
    return current is not None and bool(getattr(current, "needs_recheck", False))


def _point_name(points: object | None, point_id: str) -> str:
    if points is None or not point_id:
        return ""
    row = points.by_id(point_id)  # type: ignore[attr-defined]
    return "" if row is None else str(getattr(row, "display_name", "") or "")


def _method_name(methods: object | None, method_id: str) -> str:
    if methods is None or not method_id:
        return ""
    reader = getattr(methods, "by_id", None)
    if reader is None:
        reader = getattr(methods, "method_of", None)
    if reader is None:
        return ""
    row = reader(method_id)
    return "" if row is None else str(getattr(row, "display_name", "") or "")


def _common_ids(
    pool: list[str],
    catalog: dict[str, _Meta],
    planned: int,
    locked_common: tuple[str, ...],
    locked_personal: dict[str, tuple[str, ...]],
    evidence: dict[str, dict[str, object]],
    point_store: object | None,
    method_store: object | None,
) -> tuple[list[str], list[str], set[str]]:
    chosen = list(locked_common)
    reasons = [_LOCKED_COMMON for _ in chosen]
    reserved = set(chosen)
    for values in locked_personal.values():
        reserved.update(values)
    class_points, class_methods = _class_freq(evidence)
    need = planned - len(chosen)
    if need <= 0:
        return chosen[:planned], reasons[:planned], set(locked_common)
    ranked = sorted(
        (version_id for version_id in pool if version_id not in reserved),
        key=lambda version_id: (-_score(catalog[version_id], class_points, class_methods), version_id),
    )
    for version_id in ranked:
        if need <= 0:
            break
        score = _score(catalog[version_id], class_points, class_methods)
        reasons.append(_class_reason(catalog[version_id], class_points, class_methods, score, point_store, method_store))
        chosen.append(version_id)
        need -= 1
    return chosen, reasons, set(locked_common)


def _personal_ids(
    pool: list[str],
    catalog: dict[str, _Meta],
    target: int,
    common_ids: list[str],
    locked: tuple[str, ...],
    evidence: dict[str, object] | None,
    point_store: object | None,
    method_store: object | None,
) -> tuple[list[str], list[str], set[str], int]:
    if target <= 0:
        return [], [], set(), 0
    used = set(common_ids)
    chosen = list(locked)
    reasons = [_LOCKED_PERSONAL for _ in chosen]
    used.update(chosen)
    remain = target - len(chosen)
    if remain <= 0:
        return chosen[:target], reasons[:target], set(locked), 0
    if evidence is None:
        for version_id in _ranked(pool, catalog, {}, {}, used, set()):
            if remain <= 0:
                break
            chosen.append(version_id)
            reasons.append(_NO_EVIDENCE)
            used.add(version_id)
            remain -= 1
        return chosen, reasons, set(locked), remain
    points = evidence["points"]
    methods = evidence["methods"]
    sources = evidence["sources"]
    assert isinstance(points, dict) and isinstance(methods, dict) and isinstance(sources, set)
    matched = [
        version_id
        for version_id in _ranked(pool, catalog, points, methods, used, sources)
        if _score(catalog[version_id], points, methods) > 0
    ]
    for version_id in matched:
        if remain <= 0:
            break
        chosen.append(version_id)
        reasons.append(_weak_reason(catalog[version_id], points, methods, point_store, method_store))
        used.add(version_id)
        remain -= 1
    if remain > 0:
        for version_id in _ranked(pool, catalog, {}, {}, used, sources):
            if remain <= 0:
                break
            chosen.append(version_id)
            reasons.append(_GENERAL)
            used.add(version_id)
            remain -= 1
    return chosen, reasons, set(locked), remain


def _ranked(
    pool: list[str],
    catalog: dict[str, _Meta],
    points: dict[str, int],
    methods: dict[str, int],
    used: set[str],
    blocked: set[str],
) -> list[str]:
    return sorted(
        (version_id for version_id in pool if version_id not in used and version_id not in blocked),
        key=lambda version_id: (-_score(catalog[version_id], points, methods), version_id),
    )


def _class_freq(evidence: dict[str, dict[str, object]]) -> tuple[dict[str, int], dict[str, int]]:
    points: dict[str, int] = {}
    methods: dict[str, int] = {}
    for bucket in evidence.values():
        for key, value in bucket["points"].items():  # type: ignore[index]
            points[str(key)] = points.get(str(key), 0) + int(value)
        for key, value in bucket["methods"].items():  # type: ignore[index]
            methods[str(key)] = methods.get(str(key), 0) + int(value)
    return points, methods


def _score(meta: _Meta, points: Mapping[str, int], methods: Mapping[str, int]) -> int:
    return sum(int(points.get(point_id, 0)) for point_id in meta.points) + sum(int(methods.get(method_id, 0)) for method_id in meta.methods)


def _class_reason(
    meta: _Meta,
    points: Mapping[str, int],
    methods: Mapping[str, int],
    score: int,
    point_store: object | None,
    method_store: object | None,
) -> str:
    if score <= 0:
        return _NO_EVIDENCE
    label = _best(meta.points, points, _CLASS_POINT, lambda item: _point_name(point_store, item))
    if label:
        return label
    return _best(meta.methods, methods, _CLASS_METHOD, lambda item: _method_name(method_store, item)) or _NO_EVIDENCE


def _weak_reason(
    meta: _Meta,
    points: Mapping[str, int],
    methods: Mapping[str, int],
    point_store: object | None,
    method_store: object | None,
) -> str:
    label = _best(meta.points, points, _WEAK_POINT, lambda item: _point_name(point_store, item))
    if label:
        return label
    return _best(meta.methods, methods, _WEAK_METHOD, lambda item: _method_name(method_store, item)) or _WEAK_POINT.rstrip("：")


def _best(ids: tuple[str, ...], freq: Mapping[str, int], prefix: str, lookup: object) -> str:
    ranked = [item for item in ids if int(freq.get(item, 0)) > 0]
    if not ranked:
        return ""
    ranked.sort(key=lambda item: (-int(freq.get(item, 0)), item))
    for item in ranked:
        label = str(lookup(item))  # type: ignore[operator]
        if label:
            return prefix + label
    return ""


def _join(
    common_ids: list[str],
    common_reasons: list[str],
    common_locked: set[str],
    personal_ids: list[str],
    personal_reasons: list[str],
    personal_locked: set[str],
    catalog: dict[str, _Meta],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for version_id, reason, locked in (
        *((item, common_reasons[index], item in common_locked) for index, item in enumerate(common_ids)),
        *((item, personal_reasons[index], item in personal_locked) for index, item in enumerate(personal_ids)),
    ):
        if version_id in seen:
            continue
        seen.add(version_id)
        meta = catalog[version_id]
        rows.append(
            {
                "question_version_id": version_id,
                "slot_kind": "common" if version_id in set(common_ids) else "personalized",
                "locked": locked,
                "reason": reason,
                "stem": meta.stem,
                "question_type": meta.question_type,
                "difficulty": meta.difficulty,
                "point_ids": list(meta.points),
                "method_ids": list(meta.methods),
            }
        )
    return rows


def _pool_cards(
    pool: list[str],
    locked_common: tuple[str, ...],
    locked_personal: dict[str, tuple[str, ...]],
    catalog: dict[str, _Meta],
) -> list[dict[str, object]]:
    ids = list(pool)
    for version_id in locked_common:
        if version_id not in ids and version_id in catalog:
            ids.append(version_id)
    for values in locked_personal.values():
        for version_id in values:
            if version_id not in ids and version_id in catalog:
                ids.append(version_id)
    ids.sort()
    cards = []
    for version_id in ids:
        meta = catalog[version_id]
        cards.append(
            {
                "id": version_id,
                "stem": meta.stem,
                "type": meta.question_type,
                "difficulty": meta.difficulty,
                "point_ids": list(meta.points),
            }
        )
    return cards


def _refuse(logger: Logger, request_id: str, started: float, err: Err) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module="practice.compose",
        outcome=err.code,
        started=started,
    )
    return err
