"""Catalog HTTP. The caller must already be signed in."""

from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from backend.bootstrap.http_errors import error_response
from backend.catalog.api import ApprovalSnapshot, option_json, resolved_space, stem_json
from backend.catalog.application.catalog_search import CatalogFilter, difficulty_rejected, kept
from backend.catalog.application.import_book import import_book
from backend.catalog.application.lesson_view import lesson_tree, placement
from backend.catalog.application.publish_version import parts_for_revise, publish_version, retire_version, revise_text
from backend.identity.application.guard import admin_only, signed_in
from backend.kernel.result import Err
from backend.kernel.use_log import read_store


class ReviseBody(BaseModel):
    stem: str
    answer_text: str
    stem_parts: list[dict[str, Any]] | None = None
    option_parts: list[dict[str, Any]] | None = None


class CatalogItem(BaseModel):
    question_version_id: str
    subject_id: str
    stem: str
    answer_text: str
    question_approved: bool
    answer_approved: bool
    retired: bool
    answer_space: str = ""
    answer_space_is_default: bool = True
    formula_note: str = ""
    book_id: str = ""
    chapter_title: str = ""
    section_title: str = ""
    lesson_title: str = ""
    lesson_order: int = 0
    pdf_page: int = 0
    type: str = ""
    difficulty: str = ""
    point_ids: list[str] = []
    ability_key: str = ""


class CatalogListResponse(BaseModel):
    items: list[CatalogItem]


class BookImportBody(BaseModel):
    """Known keys only. Extra keys stay visible so the use case can reject them."""

    model_config = ConfigDict(extra="allow")

    subject_id: str
    dry_run: bool = False
    pages: list[dict[str, Any]]
    pairing: list[dict[str, Any]] = []
    answer_space: list[dict[str, Any]] = []
    toc: list[dict[str, Any]] = []
    toc_page_offset: int = 0


class BookPageReport(BaseModel):
    pdf_page: int | None
    role: str
    outcome: str
    reason: str
    volume: str = ""
    hint: str = ""


class BookQuestionReport(BaseModel):
    original_key: str
    key: str
    question_version_id: str
    outcome: str
    reason: str
    lesson_order: int | None = None


class BookImportResponse(BaseModel):
    book_id: str
    dry_run: bool
    written: bool
    reason: str
    pages: list[BookPageReport]
    questions: list[BookQuestionReport]
    staged: int
    kept: int
    skipped: int
    conflict: int
    space_changed: int = 0
    auto_paired: int = 0
    toc_changed: bool = False
    toc_chapters: int = 0
    toc_sections: int = 0
    toc_lessons: int = 0
    toc_unparsed: list[dict[str, int]] = []


def register_catalog(app: FastAPI) -> None:
    @app.get("/api/catalog", response_model=CatalogListResponse)
    def catalog_list(
        request: Request,
        point_id: str = "",
        chapter: str = "",
        question_type: str = "",
        difficulty: str = "",
        subject_id: str = "",
    ) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        query = CatalogFilter(
            point_id.strip(),
            chapter.strip(),
            question_type.strip(),
            difficulty.strip(),
            subject_id.strip(),
        )
        if difficulty_rejected(query.difficulty):
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        loop = request.app.state.loop
        tagged = _tagged_versions(loop, query.point_id) if query.restricts_point else None
        rows = loop.approvals.list_snapshots()
        ids = [row.question_version_id for row in rows]
        tagger = getattr(loop, "knowledge_tagger", None)
        links = {} if tagger is None else tagger.points_on_many(ids)
        abilities = {} if tagger is None else tagger.ability_on_many(ids)
        cached: dict[str, tuple[object, ...]] = {}
        items = []
        for row in rows:
            book_id = row.book_id or ""
            if book_id not in cached:
                cached[book_id] = () if not book_id else loop.books.lessons_of(book_id)
            placed = placement(row, cached[book_id])
            if not kept(row, str(placed["chapter_title"]), query, tagged):
                continue
            items.append(
                CatalogItem(
                    question_version_id=row.question_version_id,
                    subject_id=row.subject_id,
                    stem=row.stem,
                    answer_text=row.answer_text,
                    question_approved=row.question_approved,
                    answer_approved=row.answer_approved,
                    retired=row.retired,
                    answer_space=_space_value(row),
                    answer_space_is_default=_space_default(row),
                    formula_note=_formula_note(row),
                    book_id=str(placed["book_id"]),
                    chapter_title=str(placed["chapter_title"]),
                    section_title=str(placed["section_title"]),
                    lesson_title=str(placed["lesson_title"]),
                    lesson_order=int(placed["lesson_order"]),
                    pdf_page=int(placed["pdf_page"]),
                    type=row.type,
                    difficulty=row.difficulty,
                    point_ids=[link.knowledge_point_id for link in links.get(row.question_version_id, ())],
                    ability_key=abilities.get(row.question_version_id, ""),
                )
            )
        return JSONResponse(CatalogListResponse(items=items).model_dump())

    @app.post("/api/admin/catalog/books/{book_id}/import", response_model=BookImportResponse)
    def catalog_import_book(book_id: str, body: BookImportBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        loop = request.app.state.loop
        request_id = request.state.request_id
        started = time.perf_counter()
        saved = read_store(
            lambda: import_book(
                book_id,
                body.subject_id,
                body.pages,
                body.pairing,
                loop.questions,
                loop.answers,
                loop.approvals,
                loop.logger,
                request_id,
                dry_run=body.dry_run,
                unknown_fields=bool(body.model_extra),
                actor_user_id=getattr(request.state.actor, "user_id", ""),
                answer_space=body.answer_space,
                toc=body.toc,
                toc_page_offset=body.toc_page_offset,
                books=loop.books,
            ),
            loop.logger,
            request_id,
            "catalog.import_book",
            started,
        )
        if isinstance(saved, Err):
            return error_response(request_id, saved)
        return JSONResponse(saved.value.as_dict())

    @app.get("/api/catalog/books/{book_id}/lessons")
    def catalog_lessons(book_id: str, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        loop = request.app.state.loop
        if not loop.books.has_book(book_id):
            return error_response(request.state.request_id, Err("not_found", "the book does not exist"))
        lessons = loop.books.lessons_of(book_id)
        snapshots = loop.approvals.list_snapshots()
        return JSONResponse(lesson_tree(book_id, lessons, snapshots))

    @app.get("/api/catalog/{question_version_id}")
    def catalog_get(question_version_id: str, request: Request) -> JSONResponse:
        from backend.bootstrap.routes_maintain import _detail

        loop = request.app.state.loop
        snapshot = loop.approvals.read_snapshot(question_version_id)
        if snapshot is None:
            return error_response(request.state.request_id, Err("not_found", "the question version does not exist"))
        return JSONResponse(_detail(loop, snapshot))

    @app.post("/api/catalog/{question_version_id}/publish")
    def catalog_publish(question_version_id: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop
        result = publish_version(
            question_version_id,
            loop.approvals,
            loop.logger,
            request.state.request_id,
            publications=loop.publications,
        )
        if not isinstance(result, Err):
            audit_question(request, "question_published", result.value.question_version_id)
        return _finish(request, result)

    @app.post("/api/catalog/{question_version_id}/revise")
    def catalog_revise(question_version_id: str, body: ReviseBody, request: Request) -> JSONResponse:
        prepared = parts_for_revise(body.stem_parts, body.option_parts)
        if isinstance(prepared, Err):
            return error_response(request.state.request_id, prepared)
        stem_parts, option_parts = prepared.value
        result = revise_text(
            question_version_id,
            body.stem,
            body.answer_text,
            request.app.state.loop.approvals,
            request.app.state.loop.logger,
            request.state.request_id,
            stem_parts=stem_parts,
            option_parts=option_parts,
        )
        if not isinstance(result, Err):
            from backend.bootstrap.routes_maintain import carry_tags

            saved = result.value
            carry_tags(request.app.state.loop, question_version_id, saved.question_version_id, saved.subject_id)
            audit_question(request, "question_revised", saved.question_version_id)
        return _finish(request, result)

    @app.post("/api/catalog/{question_version_id}/retire")
    def catalog_retire(question_version_id: str, request: Request) -> JSONResponse:
        result = retire_version(
            question_version_id,
            request.app.state.loop.approvals,
            request.app.state.loop.logger,
            request.state.request_id,
        )
        if not isinstance(result, Err):
            audit_question(request, "question_retired", result.value.question_version_id)
        return _finish(request, result)


def audit_question(request: Request, action: str, question_version_id: str) -> None:
    from backend.bootstrap.routes_maintain import audit_question as write

    write(request, action, question_version_id)


def _finish(request: Request, result: object) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(_snapshot_body(result.value))  # type: ignore[attr-defined]


def _snapshot_body(snapshot: ApprovalSnapshot) -> dict[str, object]:
    return {
        "question_version_id": snapshot.question_version_id,
        "answer_version_id": snapshot.answer_version_id,
        "subject_id": snapshot.subject_id,
        "stem": snapshot.stem,
        "answer_text": snapshot.answer_text,
        "question_approved": snapshot.question_approved,
        "answer_approved": snapshot.answer_approved,
        "retired": snapshot.retired,
        "item_order": list(snapshot.item_order),
        "asset_ids": list(snapshot.asset_ids),
        "layout_template_id": snapshot.layout_template_id,
        "answer_space": _space_value(snapshot),
        "answer_space_is_default": _space_default(snapshot),
        "formula_note": _formula_note(snapshot),
        "stem_parts": stem_json(snapshot.stem_parts),
        "option_parts": option_json(snapshot.option_parts),
        "type": snapshot.type,
        "difficulty": snapshot.difficulty,
    }


def _tagged_versions(loop: object, point_id: str) -> frozenset[str]:
    """Approved-or-not ids that cite the point. The route drops unapproved rows after this."""
    tagger = getattr(loop, "knowledge_tagger", None)
    if tagger is None:
        return frozenset()
    return frozenset(tagger.versions_for_point(point_id))


def _formula_note(snapshot: ApprovalSnapshot) -> str:
    """Empty when this row stored text and math separately. Old rows say so."""
    if snapshot.stem_parts is not None:
        return ""
    return "公式未结构化"


def _space_value(snapshot: ApprovalSnapshot) -> str:
    value, _default = resolved_space(snapshot.answer_space, snapshot.type)
    return value


def _space_default(snapshot: ApprovalSnapshot) -> bool:
    _value, default = resolved_space(snapshot.answer_space, snapshot.type)
    return default
