"""Desensitized teaching packet and the local draft. This module does not call a model."""

from __future__ import annotations

from backend.kernel.result import Err, Ok
from backend.practice.application.growth_archive import term_label
from backend.practice.application.learning_report import ABILITIES, SUBJECTS
from backend.practice.application.student_history import _can_write_subject

_LIMIT = 400
_KEYS = {key for key, _label in ABILITIES}
_SUBJECTS = {code: label for code, label in SUBJECTS}
_DENIED = "没有该学科的写权限"


def prepare_draft(
    actor: object,
    student_id: str,
    subject_id: str,
    scope: str,
    term_key: str,
    grants: object,
    load_report: object,
) -> Ok[dict[str, object]] | Err:
    chosen = scope.strip()
    if chosen not in {"term", "all"} or not subject_id.strip():
        return Err("validation_failed", "validation_failed")
    if not _can_write_subject(actor, grants, student_id, subject_id):
        return Err("permission_denied", _DENIED)
    loaded = load_report()  # type: ignore[operator]
    if isinstance(loaded, Err):
        return loaded
    if not isinstance(loaded, Ok):
        return Err("validation_failed", "validation_failed")
    body = loaded.value
    if not isinstance(body, dict):
        return Err("validation_failed", "validation_failed")
    return Ok(
        {
            "packet": teaching_packet(body),
            "subject_id": subject_id.strip(),
            "scope": chosen,
            "term_key": "" if chosen == "all" else term_key,
        }
    )


def teaching_packet(report: dict[str, object]) -> dict[str, object]:
    """Teaching facts only. Name, 学号, student id, class, and review text stay out."""
    student = report.get("student") if isinstance(report.get("student"), dict) else {}
    grade = str(student.get("grade") or "")
    scope = str(report.get("scope") or "term")
    term = "" if scope == "all" else str(report.get("term_key") or "")
    subject_id = str(report.get("subject_id") or "")
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    weak = report.get("weak_points") if isinstance(report.get("weak_points"), list) else []
    prior = report.get("prerequisites") if isinstance(report.get("prerequisites"), list) else []
    trend = report.get("trajectory") if isinstance(report.get("trajectory"), list) else []
    abilities = report.get("abilities") if isinstance(report.get("abilities"), dict) else {}
    dimensions = abilities.get("dimensions") if isinstance(abilities.get("dimensions"), list) else []
    return {
        "grade_label": _grade_label(grade, term),
        "subject_name": _SUBJECTS.get(subject_id, subject_id or "未标注学科"),
        "period_label": term_label(term),
        "confirmed_count": int(summary.get("confirmed_items") or 0),
        "average_accuracy": summary.get("avg_paper_rate"),
        "score_delta": summary.get("delta"),
        "score_trend": [_trend_point(row) for row in trend if isinstance(row, dict)],
        "knowledge_mastery": [_mastery(row) for row in prior if isinstance(row, dict)],
        "weak_point_names": [str(row.get("name") or "") for row in weak if isinstance(row, dict) and row.get("name")],
        "prerequisite_names": [
            str(row.get("prerequisite_name") or "")
            for row in prior
            if isinstance(row, dict) and row.get("prerequisite_name")
        ],
        "type_rates": [_type_rate(row) for row in dimensions if isinstance(row, dict)],
    }


def prompt_messages(packet: dict[str, object]) -> list[dict[str, str]]:
    import json

    system = (
        "你是学情评语助手。只根据给定的脱敏教学事实输出一个 JSON 对象，"
        "键为 strengths、weaknesses、suggestions、suggested_abilities。"
        "不要输出姓名、学号、学校或联系方式。每段不超过 400 字。"
        "suggested_abilities 只含 concept、calculation、reasoning、presentation、reading、application，"
        "值是 0 到 100 的整数。"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(packet, ensure_ascii=False)},
    ]


def mock_draft(packet: dict[str, object]) -> dict[str, object]:
    rate = packet.get("average_accuracy")
    rate_text = "暂无" if rate is None else f"{float(rate):.1f}%"
    delta = packet.get("score_delta")
    delta_text = "暂无" if delta is None else f"{float(delta):+.1f}"
    count = int(packet.get("confirmed_count") or 0)
    strengths = _clip(
        f"{packet.get('grade_label')}{packet.get('subject_name')}在{packet.get('period_label')}"
        f"已确认 {count} 题，平均正确率 {rate_text}，成绩变化 {delta_text}。"
    )
    weak = [str(name) for name in packet.get("weak_point_names") or [] if name]  # type: ignore[union-attr]
    prior = [str(name) for name in packet.get("prerequisite_names") or [] if name]  # type: ignore[union-attr]
    if weak:
        weaknesses = _clip("薄弱知识点：" + "、".join(weak) + "。")
    else:
        weaknesses = _clip("已确认答题里还没有集中的薄弱知识点。")
    if prior:
        suggestions = _clip("建议先复习前置知识点：" + "、".join(prior) + "。")
    else:
        suggestions = _clip("建议按当前正确率继续巩固已确认的课时。")
    return {
        "strengths": strengths,
        "weaknesses": weaknesses,
        "suggestions": suggestions,
        "suggested_abilities": _scores(packet.get("type_rates")),
        "model_name": "local-template",
        "source": "mock",
    }


def draft_from_model(parsed: dict[str, object], model_name: str) -> dict[str, object]:
    return {
        "strengths": _text(parsed.get("strengths")),
        "weaknesses": _text(parsed.get("weaknesses")),
        "suggestions": _text(parsed.get("suggestions")),
        "suggested_abilities": _scores(parsed.get("suggested_abilities")),
        "model_name": _text(model_name)[:80] or "text-model",
        "source": "model",
    }


def _grade_label(grade: str, term_key: str) -> str:
    text = grade.strip()
    if text.endswith("年级") and term_key.endswith("-fall"):
        return text + "上"
    if text.endswith("年级") and term_key.endswith("-spring"):
        return text + "下"
    return text or "未标注年级"


def _trend_point(row: dict[str, object]) -> dict[str, object]:
    return {"title": str(row.get("title") or ""), "date": str(row.get("date") or ""), "pct_score": row.get("pct_score")}


def _mastery(row: dict[str, object]) -> dict[str, object]:
    return {"name": str(row.get("prerequisite_name") or ""), "mastery": row.get("mastery")}


def _type_rate(row: dict[str, object]) -> dict[str, object]:
    return {"key": row.get("key"), "label": row.get("label"), "score": row.get("score")}


def _scores(value: object) -> dict[str, int]:
    rows: list[tuple[object, object]]
    if isinstance(value, dict):
        rows = list(value.items())
    elif isinstance(value, list):
        rows = [(item.get("key"), item.get("score")) for item in value if isinstance(item, dict)]
    else:
        return {}
    found: dict[str, int] = {}
    for key, score in rows:
        name = str(key or "")
        if name not in _KEYS:
            continue
        number = _number(score)
        if number is None:
            continue
        found[name] = number
    return found


def _number(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        return None
    if number < 0:
        return 0
    if number > 100:
        return 100
    return number


def _text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return _clip(value.strip())


def _clip(text: str) -> str:
    return text[:_LIMIT]
