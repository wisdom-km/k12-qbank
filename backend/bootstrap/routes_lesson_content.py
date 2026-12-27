"""Start a lesson from its content. Joins the textbook tree, points, cards, questions, and confirmed mistakes.

Every route only reads. Student facts leave as counts, never as names.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response
from backend.identity.application.guard import signed_in
from backend.kernel.abilities import SUBJECT_ABILITIES
from backend.kernel.result import Err, Ok
from backend.knowledge.tagging import usable_points
from backend.practice.application.class_mistakes import wrong_students
from backend.practice.application.lesson_draft import (
    MAX_POINTS,
    MAX_STEPS,
    WIDGETS,
    DraftCard,
    DraftPoint,
    DraftQuestion,
    draft_lesson,
    widget_for,
)


class AudienceBody(BaseModel):
    subject_id: str
    course_id: str = ""
    student_ids: list[str] = []


class DraftBody(AudienceBody):
    point_ids: list[str]


def register_lesson_content(app: FastAPI) -> None:
    @app.get("/api/practice/teaching/content")
    def lesson_content(request: Request, subject_id: str = "math") -> JSONResponse:
        return _answer(request, subject_id, lambda subject: Ok(_content(request, subject)))

    @app.post("/api/practice/teaching/weak-points")
    def lesson_weak_points(body: AudienceBody, request: Request) -> JSONResponse:
        return _answer(request, body.subject_id, lambda subject: _weak_answer(request, subject, body))

    @app.post("/api/practice/teaching/draft")
    def lesson_draft(body: DraftBody, request: Request) -> JSONResponse:
        return _answer(request, body.subject_id, lambda subject: _draft(request, subject, body))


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


def _content(request: Request, subject: str) -> dict[str, object]:
    loop = request.app.state.loop
    points = usable_points(loop.knowledge_points.list_points(subject), subject)
    known = {row.knowledge_point_id for row in points}
    cards: dict[str, int] = {}
    for card in _cards(request, subject):
        for point_id in card.point_ids:
            cards[point_id] = cards.get(point_id, 0) + 1
    questions: dict[str, int] = {}
    for question in _questions(loop, subject):
        for point_id in question.point_ids:
            questions[point_id] = questions.get(point_id, 0) + 1
    return {
        "subject_id": subject,
        "nodes": [
            {
                "node_id": node.node_id,
                "parent_id": node.parent_id,
                "node_type": node.node_type,
                "edition": node.edition,
                "volume": node.volume,
                "title": node.title,
                "point_ids": [point_id for point_id in linked if point_id in known],
            }
            for node, linked in loop.knowledge_bank.tree(subject)
            if node.status == "approved"
        ],
        "points": [
            {
                "point_id": row.knowledge_point_id,
                "name": row.display_name,
                "chapter_name": row.chapter_name,
                "card_count": cards.get(row.knowledge_point_id, 0),
                "question_count": questions.get(row.knowledge_point_id, 0),
                "widget": widget_for(row.display_name, subject),
            }
            for row in points
        ],
        "widgets": [{"key": key, "label": label} for key, label in WIDGETS.items() if subject == "math"],
        "max_points": MAX_POINTS,
        "max_steps": MAX_STEPS,
    }


def _weak_answer(request: Request, subject: str, body: AudienceBody) -> Ok[dict[str, object]] | Err:
    students = _audience(request, subject, body)
    if isinstance(students, Err):
        return students
    loop = request.app.state.loop
    names = {
        row.knowledge_point_id: row.display_name
        for row in usable_points(loop.knowledge_points.list_points(subject), subject)
    }
    weak, unlabeled, pending = _weak(loop, subject, students.value)
    rows = [
        {"point_id": point_id, "name": names[point_id], "student_count": count}
        for point_id, count in sorted(weak.items(), key=lambda item: (-item[1], names.get(item[0], "")))
        if point_id in names
    ]
    return Ok(
        {
            "student_count": len(students.value),
            "points": rows,
            "unlabeled_question_count": unlabeled,
            "pending_recheck_count": pending,
        }
    )


def _draft(request: Request, subject: str, body: DraftBody) -> Ok[dict[str, object]] | Err:
    loop = request.app.state.loop
    points = {
        row.knowledge_point_id: DraftPoint(row.knowledge_point_id, row.display_name, tuple(row.prerequisite_ids))
        for row in usable_points(loop.knowledge_points.list_points(subject), subject)
    }
    chosen = list(dict.fromkeys(body.point_ids))
    if not chosen or len(chosen) > MAX_POINTS:
        return Err("validation_failed", f"一节课请选 1 到 {MAX_POINTS} 个知识点")
    if any(point_id not in points for point_id in chosen):
        return Err("not_found", "有的知识点已经停用，请刷新后再选")
    students = _audience(request, subject, body)
    if isinstance(students, Err):
        return students
    weak = _weak(loop, subject, students.value)[0]
    book_order = [
        point_id
        for node, linked in loop.knowledge_bank.tree(subject)
        if node.status == "approved"
        for point_id in linked
    ]
    questions = _questions(loop, subject)
    cards = _cards(request, subject)
    built = draft_lesson(chosen, points, cards, questions, list(dict.fromkeys(book_order)), weak, subject)
    stems = {row.question_version_id: row.stem for row in questions}
    for step in built["steps"]:  # type: ignore[union-attr]
        step["preview"] = stems.get(str(step["question_version_id"]), "")
    names = [points[str(point_id)].name for point_id in built["point_ids"]]  # type: ignore[union-attr]
    title = "、".join(names[:3]) + ("等" if len(names) > 3 else "")
    return Ok({"subject_id": subject, "title": title[:120], **built})


def _audience(request: Request, subject: str, body: AudienceBody) -> Ok[tuple[str, ...]] | Err:
    """Access is checked now, not when the class was made. A revoked student no longer counts."""
    loop = request.app.state.loop
    teacher = str(request.state.actor.user_id)
    if body.course_id.strip():
        course = loop.teaching.course(body.course_id.strip())
        if course is None:
            return Err("not_found", "没有找到这个小班")
        if course.teacher_id != teacher or course.subject_id != subject:
            return Err("permission_denied", "permission_denied")
        return Ok(tuple(item for item in course.student_ids if loop.auth.allow(teacher, item, subject)))
    wanted = tuple(dict.fromkeys(item.strip() for item in body.student_ids if item.strip()))
    if len(wanted) > 40:
        return Err("validation_failed", "一次最多选 40 名学生")
    if any(not loop.auth.allow(teacher, item, subject) for item in wanted):
        return Err("permission_denied", "permission_denied")
    return Ok(wanted)


def _weak(loop: object, subject: str, students: tuple[str, ...]) -> tuple[dict[str, int], int, int]:
    """Students per point, not questions per point. Three wrong questions by one student is still one student."""
    if not students:
        return {}, 0, 0
    wrong, pending = wrong_students(
        loop.practice, loop.decisions, loop.items, set(students), subject  # type: ignore[attr-defined]
    )
    links = loop.knowledge_tagger.points_on_many(sorted(wrong))  # type: ignore[attr-defined]
    found: dict[str, set[str]] = {}
    for question_id, who in wrong.items():
        for link in links.get(question_id, ()):
            found.setdefault(link.knowledge_point_id, set()).update(who)
    unlabeled = sum(1 for question_id in wrong if not links.get(question_id))
    return {point_id: len(who) for point_id, who in found.items()}, unlabeled, pending


def _cards(request: Request, subject: str) -> list[DraftCard]:
    """Only approved cards. A pending card is not ready for a class."""
    actor = request.state.actor
    rows = request.app.state.loop.knowledge_bank.list_cards(
        str(actor.role), str(actor.user_id), subject, status="approved"
    )
    return [DraftCard(row.card_id, row.title, row.card_type, tuple(row.point_ids)) for row in rows]


def _questions(loop: object, subject: str) -> list[DraftQuestion]:
    rows = [
        row
        for row in loop.approvals.list_snapshots()  # type: ignore[attr-defined]
        if row.subject_id == subject and not row.retired and row.question_approved and row.answer_approved
    ]
    links = loop.knowledge_tagger.points_on_many([row.question_version_id for row in rows])  # type: ignore[attr-defined]
    return [
        DraftQuestion(
            row.question_version_id,
            row.stem,
            row.difficulty,
            tuple(link.knowledge_point_id for link in links.get(row.question_version_id, ())),
        )
        for row in rows
    ]
