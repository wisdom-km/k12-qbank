"""Batch tagging. A suggestion is only read. A teacher's confirmation is what gets stored."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.ai.adapters.config_cipher import AesSlotCipher
from backend.ai.adapters.text_complete import TextCompleteError, post_completion
from backend.ai.application.text_channel import choose_text_channel, parse_model_object
from backend.bootstrap.http_errors import error_response
from backend.bootstrap.routes_maintain import audit_question
from backend.catalog.application.catalog_search import DIFFICULTIES
from backend.catalog.application.lesson_view import placement
from backend.identity.application.guard import signed_in
from backend.kernel.abilities import SUBJECT_ABILITIES, ability_known, abilities_of
from backend.kernel.result import Err, Ok
from backend.knowledge.models import KnowledgeFault
from backend.knowledge.tagging import (
    MAX_POINTS,
    SAVE_LIMIT,
    SUGGEST_LIMIT,
    TagAsk,
    TagSuggestion,
    suggest_by_rule,
    suggestions_from_model,
    tagging_messages,
    usable_points,
)

_FAILED = "AI 这次没有给出可用的建议，请再试一次，或者直接手动标注"
_RULE_NOTICE = "还没有启用 AI 文本接口，这次只按课时和名称匹配了知识点，难度和能力请自己选"
_REJECTED = "AI 接口地址不可用，请管理员在「共享 AI 接口」里检查"


class SuggestBody(BaseModel):
    subject_id: str
    question_version_ids: list[str]


class TagRow(BaseModel):
    question_version_id: str
    point_ids: list[str] = []
    difficulty: str = ""
    ability_key: str = ""


class TagsBody(BaseModel):
    items: list[TagRow]


def register_tagging(app: FastAPI) -> None:
    app.state.tagging_complete = _complete

    @app.get("/api/tagging/questions")
    def tagging_questions(request: Request, subject_id: str = "math") -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        subject = subject_id.strip()
        if subject not in SUBJECT_ABILITIES:
            return error_response(request.state.request_id, Err("validation_failed", "没有这个学科"))
        return JSONResponse(_desk(request.app.state.loop, subject))

    # The model may take a minute. A plain def runs in the thread pool, so other requests keep moving.
    @app.post("/api/tagging/suggest")
    def tagging_suggest(body: SuggestBody, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        found = _suggest(body, request)
        if isinstance(found, Err):
            return error_response(request.state.request_id, found)
        return JSONResponse(found.value)

    @app.put("/api/tagging/questions")
    def tagging_save(body: TagsBody, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        saved = _save(body, request)
        if isinstance(saved, Err):
            return error_response(request.state.request_id, saved)
        return JSONResponse(saved.value)


def _desk(loop: object, subject: str) -> dict[str, object]:
    rows = [row for row in loop.approvals.list_snapshots() if row.subject_id == subject and not row.retired]  # type: ignore[attr-defined]
    ids = [row.question_version_id for row in rows]
    tagger = loop.knowledge_tagger  # type: ignore[attr-defined]
    links = tagger.points_on_many(ids)
    abilities = tagger.ability_on_many(ids)
    lessons = _Lessons(loop)
    points = usable_points(loop.knowledge_points.list_points(subject), subject)  # type: ignore[attr-defined]
    items = []
    for row in rows:
        version = row.question_version_id
        placed = placement(row, lessons.of(row))
        items.append(
            {
                "question_version_id": version,
                "stem": row.stem,
                "options": list(row.options or ()),
                "answer_text": row.answer_text,
                "type": row.type,
                "approved": bool(row.question_approved and row.answer_approved),
                "chapter_title": placed["chapter_title"],
                "lesson_title": placed["lesson_title"],
                "lesson_order": placed["lesson_order"],
                "point_ids": [link.knowledge_point_id for link in links.get(version, ())],
                "difficulty": row.difficulty,
                "ability_key": abilities.get(version, ""),
            }
        )
    return {
        "subject_id": subject,
        "items": items,
        "points": [
            {"point_id": row.knowledge_point_id, "name": row.display_name, "chapter_name": row.chapter_name}
            for row in points
        ],
        "abilities": [{"key": key, "label": label} for key, label in abilities_of(subject)],
        "suggest_limit": SUGGEST_LIMIT,
        "save_limit": SAVE_LIMIT,
        "max_points": MAX_POINTS,
    }


def _suggest(body: SuggestBody, request: Request) -> Ok[dict[str, object]] | Err:
    loop = request.app.state.loop
    subject = body.subject_id.strip()
    wanted = list(dict.fromkeys(body.question_version_ids))
    if subject not in SUBJECT_ABILITIES or not wanted or len(wanted) > SUGGEST_LIMIT:
        return Err("validation_failed", f"一次最多给 {SUGGEST_LIMIT} 道题提建议")
    lessons = _Lessons(loop)
    asks: list[TagAsk] = []
    for version in wanted:
        row = loop.approvals.read_snapshot(version)
        if row is None:
            return Err("not_found", "有一道题已经不在题库里，请刷新后再试")
        if row.subject_id != subject:
            return Err("subject_mismatch", "一次只能给同一个学科的题提建议")
        title = str(placement(row, lessons.of(row))["lesson_title"])
        asks.append(TagAsk(version, subject, row.stem, tuple(row.options or ()), row.answer_text, title))
    points = usable_points(loop.knowledge_points.list_points(subject), subject)
    if not points:
        return Err("no_knowledge_points", "这个学科还没有知识点，请先在知识库里导入或新建")
    ruled = suggest_by_rule(asks, points, loop.knowledge_bank.tree(subject))
    channel = choose_text_channel(
        loop.ai_slots,
        AesSlotCipher(),
        env=os.environ.get("K12_ENV", ""),
        provider=os.environ.get("K12_AI_PROVIDER", ""),
    )
    if channel["mode"] == "rejected":
        return Err("base_url_rejected", _REJECTED)
    if channel["mode"] != "ready":
        return Ok({"source": "rule", "notice": _RULE_NOTICE, "items": [_json(row) for row in ruled]})
    # Points the lesson already suggests go first, so a long catalog cannot push them out of the prompt.
    likely = {item for row in ruled for item in row.point_ids}
    ordered = tuple(sorted(points, key=lambda row: row.knowledge_point_id not in likely))
    try:
        text = request.app.state.tagging_complete(channel, tagging_messages(subject, asks, ordered))
    except TextCompleteError:
        return Err("model_output_invalid", _FAILED)
    parsed = parse_model_object(str(text))
    if isinstance(parsed, Err):
        return Err("model_output_invalid", _FAILED)
    found = suggestions_from_model(subject, asks, ordered, parsed.value)
    if found is None:
        return Err("model_output_invalid", _FAILED)
    return Ok({"source": "model", "notice": "", "items": [_json(row) for row in found]})


def _save(body: TagsBody, request: Request) -> Ok[dict[str, object]] | Err:
    """Every row is checked before the first write, so one bad row changes nothing."""
    loop = request.app.state.loop
    rows = body.items
    if not rows or len(rows) > SAVE_LIMIT or len({row.question_version_id for row in rows}) != len(rows):
        return Err("validation_failed", f"一次最多保存 {SAVE_LIMIT} 道题，每道题只能出现一次")
    points = {row.knowledge_point_id: row for row in loop.knowledge_points.list_points()}
    checked = []
    for row in rows:
        snapshot = loop.approvals.read_snapshot(row.question_version_id)
        if snapshot is None:
            return Err("not_found", "有一道题已经不在题库里，请刷新后再试")
        chosen = tuple(dict.fromkeys(row.point_ids))
        if row.difficulty not in DIFFICULTIES or len(chosen) > MAX_POINTS:
            return Err("validation_failed", f"每道题最多标 {MAX_POINTS} 个知识点")
        for point_id in chosen:
            point = points.get(point_id)
            if point is None:
                return Err("not_found", "有一个知识点已经不存在，请刷新后再试")
            if point.subject_id != snapshot.subject_id:
                return Err("subject_mismatch", "题目和知识点不是同一个学科")
        if row.ability_key and not ability_known(snapshot.subject_id, row.ability_key):
            return Err("validation_failed", "这个学科没有这项能力")
        checked.append((snapshot, chosen, row))
    try:
        for snapshot, chosen, row in checked:
            version = snapshot.question_version_id
            loop.knowledge_tagger.force_points(version, chosen, snapshot.subject_id)
            loop.knowledge_tagger.set_ability(version, snapshot.subject_id, row.ability_key)
            if snapshot.difficulty != row.difficulty:
                loop.approvals.set_difficulty(version, row.difficulty)
            audit_question(request, "question_tagged", version)
    except KnowledgeFault as fault:
        return Err(fault.code, "保存到一半时知识点有变化，请刷新后再试")
    return Ok({"saved": len(checked)})


class _Lessons:
    """Each book's lessons are read once per request."""

    def __init__(self, loop: object) -> None:
        self._books = loop.books  # type: ignore[attr-defined]
        self._seen: dict[str, tuple[object, ...]] = {}

    def of(self, row: object) -> tuple:
        book_id = str(getattr(row, "book_id", "") or "")
        if not book_id:
            return ()
        if book_id not in self._seen:
            self._seen[book_id] = self._books.lessons_of(book_id)
        return self._seen[book_id]


def _json(row: TagSuggestion) -> dict[str, object]:
    return {
        "question_version_id": row.question_version_id,
        "point_ids": list(row.point_ids),
        "difficulty": row.difficulty,
        "ability_key": row.ability_key,
        "reason": row.reason,
    }


def _complete(channel: dict[str, object], messages: list[dict[str, str]]) -> str:
    return post_completion(
        str(channel.get("base_url") or ""),
        str(channel.get("model_name") or ""),
        str(channel.get("api_key") or ""),
        float(channel.get("timeout_sec") or 30),  # type: ignore[arg-type]
        messages,
    )
