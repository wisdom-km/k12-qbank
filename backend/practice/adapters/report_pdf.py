"""One A4 stage report. The page header has no student name."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.kernel.result import Err
from backend.practice.adapters.pdf_page import StdPdf
from backend.practice.domain.page_face import PaperPage

_LABELS = {
    "math": "数学",
    "chinese": "语文",
    "english": "英语",
    "physics": "物理",
    "chemistry": "化学",
    "biology": "生物",
    "geography": "地理",
}
_SOURCE = {"institution": "机构测试", "school": "学校统考", "paper": "已确认纸卷"}


def render_report_pdf(report: dict[str, object], org_name: str, *, include_name: bool = False) -> bytes | Err:
    """Draw the report. A missing CJK face falls back to a Latin page that still opens."""
    lines = _lines(report, org_name, include_name=include_name)
    drawn = _draw(lines)
    if isinstance(drawn, Err) and drawn.code == "pdf_font_missing":
        drawn = _draw([_latin(line) for line in lines])
    return drawn


def render_edition_pdf(snapshot: object, status: str, org_name: str) -> bytes | Err:
    """Draw one frozen edition. The edition number matches the stored snapshot."""
    body = snapshot if isinstance(snapshot, dict) else {}
    lines = _edition_lines(body, status, org_name)
    drawn = _draw(lines)
    if isinstance(drawn, Err) and drawn.code == "pdf_font_missing":
        drawn = _draw([_latin(line) for line in lines])
    return drawn


def report_filename(external_id: str, subject_id: str) -> str:
    safe = "".join(ch for ch in external_id if ch.isascii() and (ch.isalnum() or ch in "-_"))
    subject = subject_id if subject_id in _LABELS else "subject"
    return "report-" + (safe or "student") + "-" + subject + ".pdf"


def _draw(lines: list[str]) -> bytes | Err:
    pages = _pages(lines)
    return StdPdf().render_document(pages)


def _lines(report: dict[str, object], org_name: str, *, include_name: bool = False) -> list[str]:
    student = report.get("student") if isinstance(report.get("student"), dict) else {}
    assert isinstance(student, dict)
    subject = str(report.get("subject_id") or "")
    grade = str(student.get("grade") or "").strip()
    room = str(student.get("class_name") or "").strip()
    klass = (grade + " " + room).strip() or "-"
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    review = report.get("review") if isinstance(report.get("review"), dict) else {}
    auto = report.get("auto_summary") if isinstance(report.get("auto_summary"), dict) else {}
    abilities = report.get("abilities") if isinstance(report.get("abilities"), dict) else {}
    lines = [
        org_name.strip() or "机构",
        "阶段性学习报告",
        "学号 " + str(student.get("external_id") or "-"),
        *([ "姓名 " + str(student.get("name") or "").strip() ] if include_name and str(student.get("name") or "").strip() else []),
        "年级班级 " + klass,
        "学科 " + _LABELS.get(subject, subject or "-"),
        "生成日期 " + datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "阶段成绩汇总",
        "最新 " + _num(summary.get("latest_score") if isinstance(summary, dict) else None),
        "首次 " + _num(summary.get("first_score") if isinstance(summary, dict) else None),
        "变化 " + _num(summary.get("delta") if isinstance(summary, dict) else None),
        "已确认题数 " + str(summary.get("confirmed_items") if isinstance(summary, dict) else 0),
        "轨迹",
    ]
    trajectory = report.get("trajectory") if isinstance(report.get("trajectory"), list) else []
    paper_points = [point for point in trajectory if isinstance(point, dict) and point.get("source") == "paper"]
    if not trajectory:
        lines.append("暂无成绩")
    if not paper_points:
        lines.append("暂无有效完整卷成绩")
    for point in trajectory:
        if not isinstance(point, dict):
            continue
        source = _SOURCE.get(str(point.get("source") or ""), str(point.get("source") or ""))
        lines.append(
            str(point.get("date") or "-")
            + " "
            + source
            + " "
            + str(point.get("title") or "")
            + " "
            + _num(point.get("score"))
            + "/"
            + _num(point.get("max_score"))
        )
    lines.append("综合能力")
    dimensions = abilities.get("dimensions") if isinstance(abilities, dict) else []
    if isinstance(dimensions, list):
        for item in dimensions:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label") or item.get("key") or "")
            score = item.get("score")
            if score is None:
                lines.append(label + " 证据不足")
            else:
                lines.append(label + " " + _num(score))
    rating = review.get("teacher_rating") if isinstance(review, dict) else None
    lines.append("老师综合评分 " + ("未评分" if rating is None else str(rating)))
    lines.extend(_block("优势", review, auto, "strengths"))
    lines.extend(_block("薄弱", review, auto, "weaknesses"))
    lines.extend(_block("建议", review, auto, "suggestions"))
    return lines


def _edition_lines(snapshot: dict[str, object], status: str, org_name: str) -> list[str]:
    edition = int(snapshot.get("edition_no") or 0)
    state = status if status in {"published", "paused", "superseded"} else "published"
    metrics = str(snapshot.get("metrics_version") or "2026.12.13")
    lines = [
        org_name.strip() or "机构",
        "正式学习报告",
        "edition v" + str(edition),
        "metrics " + metrics,
        "status " + state,
    ]
    if state == "paused":
        lines.append("banner paused-outgoing")
        lines.append("已暂停外发")
    elif state == "superseded":
        lines.append("banner historical")
        lines.append("已有更新更正版，本件为历史版本")
    else:
        lines.append("banner current")
    lines.append("第 v" + str(edition) + " 版")
    lines.append("发布时间 " + str(snapshot.get("published_at") or "-"))
    lines.append("指标版本 " + metrics)
    summary = snapshot.get("summary") if isinstance(snapshot.get("summary"), dict) else {}
    lines.append("已确认题数 " + str(summary.get("confirmed_items") if isinstance(summary, dict) else 0))
    lines.append("完全正确率 " + _num(summary.get("full_correct_rate") if isinstance(summary, dict) else None))
    lines.append("新六维能力")
    for item in snapshot.get("ability_v2") if isinstance(snapshot.get("ability_v2"), list) else []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or item.get("key") or "")
        score = item.get("score")
        lines.append(label + (" 证据不足" if score is None else " " + _num(score)))
    lines.append("学习习惯")
    for item in snapshot.get("habits") if isinstance(snapshot.get("habits"), list) else []:
        if not isinstance(item, dict):
            continue
        lines.append(str(item.get("label") or item.get("key") or "") + " " + str(item.get("status") or "-"))
    lines.append("advice " + _advice_token(snapshot.get("family_advice")))
    lines.append("家庭建议 " + (str(snapshot.get("family_advice") or "").strip() or "待评估"))
    lines.append("下阶段 " + (str(snapshot.get("next_plan") or "").strip() or "待评估"))
    return lines


def _advice_token(value: object) -> str:
    import re

    found = re.search(r"[A-Za-z0-9][A-Za-z0-9_-]{0,19}", str(value or ""))
    return found.group(0) if found else "none"


def _block(title: str, review: object, auto: object, key: str) -> list[str]:
    saved = str(review.get(key) or "").strip() if isinstance(review, dict) else ""
    generated = str(auto.get(key) or "").strip() if isinstance(auto, dict) else ""
    if saved:
        body = saved
        mark = "老师已保存"
    elif generated:
        body = generated
        mark = "基于已确认答题数据汇总"
    else:
        body = "待评估"
        mark = "待评估"
    return [title + " " + mark, *(_wrap(body))]


def _pages(lines: list[str]) -> tuple[PaperPage, ...]:
    chunks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        for part in _wrap(line):
            current.append(part)
            if len(current) >= 34:
                chunks.append(current)
                current = []
    if current or not chunks:
        chunks.append(current)
    count = len(chunks)
    faces: list[PaperPage] = []
    for index, chunk in enumerate(chunks, start=1):
        y = 800.0
        rows: list[tuple[str, float, float, float]] = []
        for text in chunk:
            rows.append((text, 48.0, y, 12.0))
            y -= 20.0
        faces.append(
            PaperPage(
                question_version_id="",
                answer_version_id="",
                formula="",
                student_id="",
                page_number=index,
                item_order=(),
                asset_ids=(),
                layout_template_id="",
                paper_id="report",
                page_count=count,
                flow=True,
                flow_lines=tuple(rows),
            )
        )
    return tuple(faces)


def _wrap(text: str) -> list[str]:
    raw = " ".join(str(text).split())
    if not raw:
        return ["-"]
    size = 28
    return [raw[index : index + size] for index in range(0, len(raw), size)]


def _num(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "-"
    return f"{float(value):.1f}"


def _latin(text: str) -> str:
    kept = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in text)
    compact = " ".join(kept.split())
    return compact or "-"
