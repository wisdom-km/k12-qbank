"""Question maintenance and knowledge points. Issued papers stay insert-only."""

from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response
from backend.bootstrap.routes_catalog import _snapshot_body
from backend.catalog.application.catalog_search import DIFFICULTIES
from backend.catalog.application.lesson_view import placement
from backend.catalog.application.option_lines import option_parts_from_lines
from backend.catalog.application.publish_version import restore_version, retire_version, revise_text
from backend.identity.application.guard import signed_in
from backend.identity.application.notes import note, started
from backend.kernel.abilities import abilities_of, ability_known
from backend.kernel.result import Err
from backend.knowledge.models import GRADE_BANDS, KnowledgeFault, KnowledgePoint


class MaintainBody(BaseModel):
    stem: str | None = None
    answer_text: str | None = None
    options: list[str] | None = None
    point_ids: list[str] | None = None
    difficulty: str | None = None
    ability_key: str | None = None


class PointBody(BaseModel):
    point_id: str
    subject_id: str
    name: str
    grade_band: str = "junior"
    parent_id: str = ""
    prerequisite_ids: list[str] = []
    chapter_name: str = ""


def register_maintain(app: FastAPI) -> None:
    @app.put("/api/catalog/{question_version_id}/revise")
    def catalog_maintain(question_version_id: str, body: MaintainBody, request: Request) -> JSONResponse:
        return _revise(question_version_id, body, request)

    @app.post("/api/catalog/{question_version_id}/restore")
    def catalog_restore(question_version_id: str, request: Request) -> JSONResponse:
        return _restore(question_version_id, request)

    @app.get("/api/catalog/{question_version_id}/source-image")
    def source_image(question_version_id: str, request: Request) -> Response:
        return _image(question_version_id, request)

    @app.get("/api/knowledge/points")
    def points_list(request: Request, subject_id: str = "", grade_band: str = "") -> JSONResponse:
        return _points(request, subject_id, grade_band)

    @app.post("/api/knowledge/points")
    def points_create(body: PointBody, request: Request) -> JSONResponse:
        return _save_point(body, request)

    @app.put("/api/knowledge/points/{point_id}")
    def points_update(point_id: str, body: PointBody, request: Request) -> JSONResponse:
        body.point_id = point_id
        return _save_point(body, request)


def _revise(question_version_id: str, body: MaintainBody, request: Request) -> JSONResponse:
    refused = signed_in(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    loop = request.app.state.loop
    snapshot = loop.approvals.read_snapshot(question_version_id)
    if snapshot is None:
        return error_response(request.state.request_id, Err("not_found", "the question version does not exist"))
    if body.difficulty is not None and body.difficulty not in DIFFICULTIES:
        return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
    if body.ability_key and not ability_known(snapshot.subject_id, body.ability_key):
        return error_response(request.state.request_id, Err("validation_failed", "这个学科没有这项能力"))
    option_parts = None
    if body.options is not None:
        built = option_parts_from_lines(body.options)
        if isinstance(built, Err):
            return error_response(request.state.request_id, built)
        option_parts = built.value
    unknown = _points_problem(loop, body.point_ids, snapshot.subject_id)
    if unknown is not None:
        return error_response(request.state.request_id, unknown)
    result = revise_text(
        question_version_id,
        snapshot.stem if body.stem is None else body.stem,
        snapshot.answer_text if body.answer_text is None else body.answer_text,
        loop.approvals,
        loop.logger,
        request.state.request_id,
        option_parts=option_parts,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    saved = result.value
    if body.difficulty is not None and saved.difficulty != body.difficulty:
        loop.approvals.set_difficulty(saved.question_version_id, body.difficulty)
        saved = loop.approvals.read_snapshot(saved.question_version_id) or saved
    if loop.knowledge_tagger is not None:
        try:
            carry_tags(loop, question_version_id, saved.question_version_id, saved.subject_id)
            if body.point_ids is not None:
                loop.knowledge_tagger.force_points(saved.question_version_id, tuple(body.point_ids), saved.subject_id)
            if body.ability_key is not None:
                loop.knowledge_tagger.set_ability(saved.question_version_id, saved.subject_id, body.ability_key)
        except KnowledgeFault as exc:
            return error_response(request.state.request_id, Err(exc.code, exc.code))
    _audit(request, "question_revised", saved.question_version_id)
    return JSONResponse(_detail(loop, saved))


def carry_tags(loop: object, old_id: str, new_id: str, subject_id: str) -> None:
    """Editing the text makes a new version. It still tests the same thing, so the labels follow."""
    tagger = getattr(loop, "knowledge_tagger", None)
    if tagger is None or old_id == new_id:
        return
    tagger.force_points(new_id, tuple(link.knowledge_point_id for link in tagger.points_on(old_id)), subject_id)
    tagger.force_methods(new_id, tuple(link.method_id for link in tagger.methods_on(old_id)))
    tagger.set_ability(new_id, subject_id, tagger.ability_on_many((old_id,)).get(old_id, ""))


def _points_problem(loop: object, point_ids: list[str] | None, subject_id: str) -> Err | None:
    """Checked before the new version is stored, so a bad tag cannot leave a half-made version behind."""
    store = loop.knowledge_points  # type: ignore[attr-defined]
    if not point_ids or store is None or loop.knowledge_tagger is None:  # type: ignore[attr-defined]
        return None
    for point_id in point_ids:
        point = store.by_id(point_id)
        if point is None:
            return Err("not_found", "not_found")
        if subject_id and point.subject_id != subject_id:
            return Err("subject_mismatch", "subject_mismatch")
    return None


def _restore(question_version_id: str, request: Request) -> JSONResponse:
    refused = signed_in(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    loop = request.app.state.loop
    result = restore_version(question_version_id, loop.approvals, loop.logger, request.state.request_id)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    _audit(request, "question_restored", result.value.question_version_id)
    return JSONResponse(_detail(loop, result.value))


def audit_question(request: Request, action: str, question_version_id: str) -> None:
    _audit(request, action, question_version_id)


def _image(question_version_id: str, request: Request) -> Response:
    refused = signed_in(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    loop = request.app.state.loop
    snapshot = loop.approvals.read_snapshot(question_version_id)
    if snapshot is None:
        return error_response(request.state.request_id, Err("not_found", "the question version does not exist"))
    found = _image_bytes(loop, snapshot)
    if found is None:
        return error_response(request.state.request_id, Err("not_found", "not_found"))
    data, media = found
    return Response(content=data, media_type=media, headers={"X-Content-Type-Options": "nosniff"})


def _points(request: Request, subject_id: str, grade_band: str) -> JSONResponse:
    refused = signed_in(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    if grade_band and grade_band not in GRADE_BANDS:
        return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
    store = request.app.state.loop.knowledge_points
    rows = () if store is None else store.list_points(subject_id, grade_band)
    return JSONResponse({"points": [_point_body(row) for row in rows]})


def _save_point(body: PointBody, request: Request) -> JSONResponse:
    refused = signed_in(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    store = request.app.state.loop.knowledge_points
    if store is None:
        return error_response(request.state.request_id, Err("not_found", "not_found"))
    point = KnowledgePoint(
        body.point_id.strip(),
        body.subject_id.strip(),
        body.name.strip(),
        body.chapter_name.strip(),
        body.grade_band.strip() or "junior",
        body.parent_id.strip(),
        tuple(item.strip() for item in body.prerequisite_ids if item.strip()),
    )
    try:
        store.save(point)
    except KnowledgeFault as exc:
        return error_response(request.state.request_id, Err(exc.code, exc.code, exc.extra or None))
    saved = store.by_id(point.knowledge_point_id) or point
    return JSONResponse(_point_body(saved))


def _detail(loop: object, snapshot: object) -> dict[str, object]:
    body = _snapshot_body(snapshot)  # type: ignore[arg-type]
    body["options"] = list(getattr(snapshot, "options", ()) or ())
    lessons = ()
    book_id = str(getattr(snapshot, "book_id", "") or "")
    if book_id and getattr(loop, "books", None) is not None:
        lessons = loop.books.lessons_of(book_id)  # type: ignore[attr-defined]
    body["lesson"] = placement(snapshot, lessons)  # type: ignore[arg-type]
    tagger = getattr(loop, "knowledge_tagger", None)
    links = () if tagger is None else tagger.points_on(snapshot.question_version_id)  # type: ignore[attr-defined]
    body["point_ids"] = [link.knowledge_point_id for link in links]
    version_id = snapshot.question_version_id  # type: ignore[attr-defined]
    body["ability_key"] = "" if tagger is None else tagger.ability_on_many((version_id,)).get(version_id, "")
    body["abilities"] = [{"key": key, "label": label} for key, label in abilities_of(str(body["subject_id"]))]
    image = _image_bytes(loop, snapshot)
    version = snapshot.question_version_id  # type: ignore[attr-defined]
    body["source_image_url"] = None if image is None else "/api/catalog/" + version + "/source-image"
    return body


def _image_bytes(loop: object, snapshot: object) -> tuple[bytes, str] | None:
    read = getattr(getattr(loop, "files", None), "read", None)
    if read is None:
        return None
    for file_id in getattr(snapshot, "asset_ids", ()) or ():
        data = read(str(file_id))
        if not data:
            continue
        if data.startswith(b"\x89PNG"):
            return data, "image/png"
        if data.startswith(b"\xff\xd8\xff"):
            return data, "image/jpeg"
    return None


def _point_body(point: KnowledgePoint) -> dict[str, object]:
    return {
        "point_id": point.knowledge_point_id,
        "subject_id": point.subject_id,
        "name": point.display_name,
        "chapter_name": point.chapter_name,
        "grade_band": point.grade_band,
        "parent_id": point.parent_id,
        "prerequisite_ids": list(point.prerequisite_ids),
        "status": point.status,
        "current_version": point.current_version,
        "merged_into_id": point.merged_into_id,
    }


def _audit(request: Request, action: str, question_version_id: str) -> None:
    note(
        request.app.state.deps,
        request.state.request_id,
        started(),
        action=action,
        actor=request.state.actor,
        target_kind="question",
        target_id=question_version_id,
        outcome="ok",
        detail=json.dumps({"question_version_id": question_version_id}, ensure_ascii=True),
    )
