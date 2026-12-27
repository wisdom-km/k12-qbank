"""Practice sheets from mistakes: who is weak where, a preview per student, and the papers.

The first two routes only read. The third issues through the same batch as every other paper.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.bootstrap.batch_http import SheetPlan, respond_varied
from backend.bootstrap.http_errors import error_response
from backend.bootstrap.routes_practice import BatchIssueBody
from backend.identity.application.guard import signed_in
from backend.kernel.abilities import SUBJECT_ABILITIES
from backend.kernel.result import Err, Ok
from backend.knowledge.tagging import usable_points
from backend.practice.application.consolidation import (
    MAX_ITEMS,
    MAX_PER_POINT,
    MAX_POINTS,
    met_questions,
    open_mistakes,
    plan_sheet,
    sheet_questions,
    weak_rows,
)
from backend.practice.application.consolidation_link import SheetItem, check_links, link_sheet
from backend.practice.application.lesson_draft import DraftPoint
from backend.practice.application.paper_access import granted_pairs
from backend.practice.application.paper_face import day_stamp

_MAX_STUDENTS = 100


class SheetAsk(BaseModel):
    student_id: str
    point_ids: list[str] = []
    mistake_ids: list[str] = []


class DraftBody(BaseModel):
    subject_id: str
    students: list[SheetAsk]
    per_point: int = 2
    include_redo: bool = True


class SheetItemBody(BaseModel):
    question_version_id: str
    kind: str = "practice"
    mistake_id: str = ""


class SheetBody(BaseModel):
    student_id: str
    point_ids: list[str]
    items: list[SheetItemBody]


class IssueSheetsBody(BaseModel):
    subject_id: str
    students: list[SheetBody]
    operation_key: str = Field(min_length=1, max_length=80)
    paper_title: str = ""
    template_id: str | None = None


def register_consolidation(app: FastAPI) -> None:
    @app.get("/api/practice/consolidation/weak-points")
    def weak_points(request: Request, subject_id: str = "math") -> JSONResponse:
        return _answer(request, subject_id, lambda subject: Ok(_weak(request, subject)))

    @app.post("/api/practice/consolidation/preview")
    def preview(body: DraftBody, request: Request) -> JSONResponse:
        return _answer(request, body.subject_id, lambda subject: _preview(request, subject, body))

    @app.post("/api/practice/consolidation/papers")
    def papers(body: IssueSheetsBody, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        return _issue(request, body)


def _answer(request: Request, subject_id: str, work: object) -> JSONResponse:
    refused = signed_in(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    subject = subject_id.strip()
    if subject not in SUBJECT_ABILITIES:
        return error_response(request.state.request_id, Err("validation_failed", "没有这个学科"))
    found = work(subject)  # type: ignore[operator]
    if isinstance(found, Err):
        return error_response(request.state.request_id, found)
    return JSONResponse(found.value)


def _points(loop: object, subject: str) -> dict[str, DraftPoint]:
    return {
        row.knowledge_point_id: DraftPoint(row.knowledge_point_id, row.display_name, tuple(row.prerequisite_ids))
        for row in usable_points(loop.knowledge_points.list_points(subject), subject)  # type: ignore[attr-defined]
    }


def _weak(request: Request, subject: str) -> dict[str, object]:
    """Only students this person may issue for today. A withdrawn grant drops out by itself."""
    loop = request.app.state.loop
    teacher = str(request.state.actor.user_id)
    points = _points(loop, subject)
    with request.app.state.opener() as db:
        pairs = granted_pairs(db.grants, teacher)
    students = sorted({student for student, granted in pairs if granted == subject and loop.auth.allow(teacher, student, subject)})
    found, recheck = open_mistakes(loop.mistakes, loop.decisions, loop.knowledge_tagger, points, students, subject)
    return {
        "subject_id": subject,
        **weak_rows(found, recheck, points),
        "all_points": [{"point_id": row.point_id, "name": row.name} for row in points.values()],
        "max_points": MAX_POINTS,
        "max_per_point": MAX_PER_POINT,
        "max_items": MAX_ITEMS,
    }


def _preview(request: Request, subject: str, body: DraftBody) -> Ok[dict[str, object]] | Err:
    loop = request.app.state.loop
    teacher = str(request.state.actor.user_id)
    asked = {row.student_id.strip(): tuple(dict.fromkeys(row.point_ids)) for row in body.students}
    if not asked or len(asked) > _MAX_STUDENTS or len(asked) != len(body.students):
        return Err("validation_failed", f"一次请选 1 到 {_MAX_STUDENTS} 名学生，不要重复")
    if not 0 <= body.per_point <= MAX_PER_POINT:
        return Err("validation_failed", f"每个知识点的新题请在 0 到 {MAX_PER_POINT} 道之间")
    if any(not loop.auth.allow(teacher, student, subject) for student in asked):
        return Err("permission_denied", "permission_denied")
    only = {row.student_id.strip(): frozenset(row.mistake_ids) for row in body.students}
    points = _points(loop, subject)
    for student, chosen in asked.items():
        if not (chosen or only[student]) or len(chosen) > MAX_POINTS:
            return Err("validation_failed", f"每名学生请选 1 到 {MAX_POINTS} 个知识点")
        if any(item not in points for item in chosen):
            return Err("not_found", "有的知识点已经停用，请刷新后再选")
    students = list(asked)
    found, _recheck = open_mistakes(loop.mistakes, loop.decisions, loop.knowledge_tagger, points, students, subject)
    wanted = {item for chosen in asked.values() for item in chosen}
    wanted |= {need for item in wanted for need in points[item].prerequisite_ids}
    questions = sheet_questions(
        loop.approvals, loop.publications, loop.knowledge_tagger, subject, wanted, {row.question_version_id for row in found}
    )
    met = met_questions(loop.practice, loop.items, students, subject)
    sheets = [
        {
            "student_id": student,
            **plan_sheet(
                chosen,
                points,
                [row for row in found if row.student_id == student],
                questions,
                met[student],
                body.per_point,
                body.include_redo,
                only[student],
            ),
        }
        for student, chosen in asked.items()
    ]
    return Ok({"subject_id": subject, "students": sheets})


def _issue(request: Request, body: IssueSheetsBody) -> JSONResponse:
    loop = request.app.state.loop
    teacher = str(request.state.actor.user_id)
    subject = body.subject_id.strip()
    sheets = {
        row.student_id.strip(): tuple(SheetItem(item.question_version_id.strip(), item.kind, item.mistake_id.strip()) for item in row.items)
        for row in body.students
    }
    problem: Err | None = None
    if len(sheets) != len(body.students):
        problem = Err("validation_failed", "同一名学生出现了两次")
    elif any(not loop.auth.allow(teacher, student, subject) for student in sheets):
        problem = Err("permission_denied", "permission_denied")
    elif any(len(items) > MAX_ITEMS for items in sheets.values()):
        problem = Err("validation_failed", f"每张巩固单最多 {MAX_ITEMS} 道题")
    problem = problem or check_links(loop.mistakes, subject, sheets)
    if problem is not None:
        return error_response(request.state.request_id, problem)
    points = _points(loop, subject)
    headings = {
        row.student_id.strip(): tuple(points[item].name for item in dict.fromkeys(row.point_ids) if item in points)
        for row in body.students
    }
    lost: dict[str, int] = {}

    def finish(payload: dict[str, object]) -> dict[str, object]:
        printed = True
        for row in payload["results"]:  # type: ignore[attr-defined]
            student, paper_id = str(row["student_id"]), str(row["paper_id"])
            if not paper_id:
                continue
            missed = link_sheet(
                loop.mistakes, loop.decisions, paper_id, sheets[student], teacher, loop.logger, request.state.request_id
            )
            if missed:
                lost[student] = missed
            paper = loop.practice.get_paper(paper_id)
            printed = printed and paper is not None and '"heading"' in paper.layout_params
        return {"heading_printed": printed, "unlinked": lost}

    today = request.app.state.deps.clock.now().date().isoformat()
    batch = BatchIssueBody(
        student_ids=list(sheets),
        subject_id=subject,
        student_items=[
            {"student_id": student, "items": [{"question_version_id": item.question_version_id} for item in items]}
            for student, items in sheets.items()
        ],
        review_version_id="rev-1",
        template_id=body.template_id,
        paper_title=body.paper_title.strip() or "巩固单 · " + day_stamp(today),
        operation_key=body.operation_key,
    )
    intent = {
        "links": {student: [[item.kind, item.mistake_id] for item in items] for student, items in sorted(sheets.items())},
        "point_ids": {row.student_id.strip(): list(row.point_ids) for row in body.students},
    }
    return respond_varied(batch, request, teacher, body.operation_key.strip(), batch.student_items, SheetPlan(headings, intent, finish))
