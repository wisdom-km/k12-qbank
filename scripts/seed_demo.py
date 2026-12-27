"""Fill a local development server with synthetic classroom data for a UI walkthrough.

Talks HTTP to 127.0.0.1 only. Every name, number, and photo is synthetic.
Start the app in memory mode first, then: python scripts/seed_demo.py --port 8790
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import random
import struct
import sys
import urllib.error
import urllib.request
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET  # noqa: E402

BOOK = "demo-g7a-rational"
ROOMS = ("演示一班", "演示二班")
STUDENTS = (
    "合成安一", "合成白二", "合成陈三", "合成丁四", "合成方五", "合成高六", "合成何七",
    "合成江八", "合成柯九", "合成林十", "合成马甲", "合成宁乙", "合成欧丙", "合成潘丁",
)
# lesson, kind, stem, answer, options
QUESTIONS = (
    (1, "choice", "下列各数中，是负数的是", "C", ("0", "3", "-2", r"\frac{1}{2}")),
    (1, "choice", "如果向东走 5 米记作 +5 米，那么向西走 3 米记作", "B", ("+3 米", "-3 米", "+8 米", "-8 米")),
    (1, "blank", "把 -1.5、0、2、-3 中的整数写出来：____", "0、2、-3", ()),
    (1, "blank", "温度由 -2 ℃ 上升 5 ℃ 后是 ____ ℃", "3", ()),
    (1, "worked", "某仓库一周进出粮食记录为 +26、-32、-15、+34（吨）。求这一周库存的变化量。", "增加 13 吨", ()),
    (2, "choice", "数轴上表示 -3 的点到原点的距离是", "A", ("3", "-3", "6", "0")),
    (2, "choice", "在数轴上，位于 -2 和 2 之间的整数共有", "C", ("5 个", "4 个", "3 个", "2 个")),
    (2, "blank", "数轴上到原点距离为 4 的点表示的数是 ____", "4 或 -4", ()),
    (2, "worked", "在数轴上画出表示 -2.5、0、1、3 的点，并用“<”连接。", "-2.5 < 0 < 1 < 3", ()),
    (3, "choice", "计算 |-7| 的结果是", "D", ("-7", r"\frac{1}{7}", "0", "7")),
    (3, "choice", "若 |a| = 5，则 a 的值是", "C", ("5", "-5", "5 或 -5", "0")),
    (3, "blank", "比较大小：-|-3| ____ -(-3)", "<", ()),
    (3, "worked", "已知 |x - 2| + |y + 3| = 0，求 x + y 的值。", "-1", ()),
    (4, "choice", "计算 (-3) + 5 的结果是", "B", ("-2", "2", "8", "-8")),
    (4, "choice", "计算 (-8) + (-4) 的结果是", "A", ("-12", "12", "-4", "4")),
    (4, "blank", "计算：(-6) + 6 = ____", "0", ()),
    (4, "blank", "计算：4 - (-3) = ____", "7", ()),
    (4, "worked", "计算：(-12) + 7 + (-8) + 13，并写出每一步使用的运算律。", "0", ()),
    (5, "choice", r"计算 (-6) \div 3 的结果是", "B", ("2", "-2", "-18", "18")),
    (5, "blank", r"计算：(-4) \times (-5) = ____", "20", ()),
    (5, "blank", "计算：(-2)^{3} = ____", "-8", ()),
    (5, "worked", r"计算：-1^{4} - (1 - 0.5) \times \frac{1}{3} \times [2 - (-3)^{2}]。", r"\frac{1}{6}", ()),
)
LESSONS = ("正数和负数", "数轴", "绝对值", "有理数的加减法", "有理数的乘除与乘方")
# id, name, prerequisite ids. The catalog refuses a point whose prerequisite is not stored yet, so order matters.
POINTS = (
    ("kp-demo-sign", "正数和负数", ()),
    ("kp-demo-class", "有理数的分类", ("kp-demo-sign",)),
    ("kp-demo-line", "数轴", ("kp-demo-sign",)),
    ("kp-demo-opposite", "相反数", ("kp-demo-line",)),
    ("kp-demo-abs", "绝对值", ("kp-demo-line", "kp-demo-opposite")),
    ("kp-demo-add", "有理数加法", ("kp-demo-abs",)),
    ("kp-demo-subtract", "有理数减法", ("kp-demo-add", "kp-demo-opposite")),
    ("kp-demo-multiply", "有理数乘除", ("kp-demo-abs",)),
    ("kp-demo-power", "乘方与混合运算", ("kp-demo-multiply", "kp-demo-subtract")),
)
TEXTBOOKS = (
    ("demo-book-a", "演示教材甲", "七年级上册", "第一章 有理数", (
        ("正数和负数", ("kp-demo-sign", "kp-demo-class")),
        ("数轴、相反数与绝对值", ("kp-demo-line", "kp-demo-opposite", "kp-demo-abs")),
        ("有理数的加减法", ("kp-demo-add", "kp-demo-subtract")),
        ("有理数的乘除与乘方", ("kp-demo-multiply", "kp-demo-power")),
    )),
    ("demo-book-b", "Demo Textbook B", "Grade 7", "Unit 1 Rational Numbers", (
        ("Numbers on a line", ("kp-demo-line", "kp-demo-abs")),
        ("Adding and subtracting", ("kp-demo-opposite", "kp-demo-add", "kp-demo-subtract")),
    )),
)
# point, card type, title, sections. Written for the demo, not copied from a book.
CARDS = (
    ("kp-demo-sign", "concept", "正数和负数", (("意义", "用正数和负数表示一对意义相反的量。"), ("注意", "0 既不是正数，也不是负数。"))),
    ("kp-demo-line", "concept", "数轴的三要素", (("定义", "规定了原点、正方向和单位长度的直线叫做数轴。"), ("画法", "先画直线，再定原点和正方向，最后取单位长度。"))),
    ("kp-demo-opposite", "concept", "相反数", (("定义", "只有符号不同的两个数互为相反数。0 的相反数是 0。"), ("数轴上看", "两个点在原点两侧，到原点的距离相等。"))),
    ("kp-demo-abs", "formula", "绝对值的意义", (("定义", "一个数在数轴上到原点的距离，叫做这个数的绝对值。"), ("分类", r"$|a| = a\ (a \ge 0)$，$|a| = -a\ (a < 0)$"), ("易错", "$-|-3| = -3$，先求绝对值，再看外面的负号。"))),
    ("kp-demo-add", "method", "有理数加法的步骤", (("先定符号", "同号取原来的符号，异号取绝对值较大的数的符号。"), ("再算大小", "同号相加，异号用大的绝对值减小的绝对值。"))),
    ("kp-demo-subtract", "method", "减法变加法", (("法则", "减去一个数，等于加上这个数的相反数。"), ("例", "$4 - (-3) = 4 + 3 = 7$"))),
    ("kp-demo-multiply", "method", "乘除先定符号", (("法则", "同号得正，异号得负，再把绝对值相乘除。"),)),
)
# lesson -> point, difficulty, ability. Lesson 4 and 5 stay unlabeled, so the tagging desk has work to show.
LABELS = {
    1: ("kp-demo-sign", "basic", "conceptual_understanding"),
    2: ("kp-demo-line", "basic", "spatial_intuition"),
    3: ("kp-demo-abs", "medium", "logical_reasoning"),
}
KINDS = {"choice": "single_choice", "blank": "fill_blank", "worked": "solution"}


class Http:
    def __init__(self, base: str, username: str) -> None:
        self.base = base
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self._csrf = ""
        body = self.send("POST", "/api/login", {"username": username, "secret": SYNTH_SECRET})
        self._csrf = str(body["csrf_token"])

    def send(self, method: str, path: str, body: object = None, *, raw: bytes | None = None) -> dict:
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode("utf-8"))
        headers = {"Content-Type": "application/json" if raw is None else "image/png", "X-Request-Id": "seed-demo"}
        if self._csrf:
            headers["X-K12-CSRF"] = self._csrf
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as fault:
            text = fault.read().decode("utf-8", errors="replace")[:300]
            raise SystemExit(f"SEED DEMO FAIL: {method} {path} {fault.code} {text}") from fault


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    rng = random.Random(7)
    admin = Http(base, ACTOR_ADMIN_ID)
    teacher = Http(base, ACTOR_TEACHER_ID)
    questions = _book(admin, teacher)
    labeled = _labels(admin, teacher)
    students = _students(admin)
    counts = _rounds(teacher, students, questions, rng)
    _teaching(teacher, students, questions)
    print(f"SEED DEMO PASS: questions={len(questions)} labeled={labeled} students={len(students)} " + counts)
    return 0


def _book(admin: Http, teacher: Http) -> list[dict]:
    pages = []
    for lesson in range(1, len(LESSONS) + 1):
        rows = [row for row in QUESTIONS if row[0] == lesson]
        pages.append(_page(lesson, rows))
    toc = "## 第一章 有理数\n" + "".join(f"{title} \u2026 {no}\n" for no, title in enumerate(LESSONS, start=1))
    report = admin.send(
        "POST",
        f"/api/admin/catalog/books/{BOOK}/import",
        {"subject_id": "math", "dry_run": False, "pages": pages, "pairing": [],
         "toc": [{"pdf_page": 1, "text": toc}], "toc_page_offset": 0},
    )
    if not report.get("written"):
        raise SystemExit("SEED DEMO FAIL: import " + json.dumps(report, ensure_ascii=False)[:600])
    listed = teacher.send("GET", "/api/catalog?subject_id=math")["items"]
    mine = [row for row in listed if row["question_version_id"] not in {"q-v1", "q-v2"}]
    # The last few stay unpublished, so the review queue is not empty.
    ready = mine[:-3]
    for row in ready:
        teacher.send("POST", f"/api/catalog/{row['question_version_id']}/publish", {})
    return ready


def _labels(admin: Http, teacher: Http) -> int:
    for point_id, name, prior in POINTS:
        admin.send(
            "POST",
            "/api/knowledge/points",
            {"point_id": point_id, "subject_id": "math", "name": name, "chapter_name": "第一章 有理数", "prerequisite_ids": list(prior)},
        )
    rows = teacher.send("GET", "/api/tagging/questions?subject_id=math")["items"]
    items = []
    for row in rows:
        found = LABELS.get(int(row["lesson_order"] or 0))
        if found:
            items.append({"question_version_id": row["question_version_id"], "point_ids": [found[0]], "difficulty": found[1], "ability_key": found[2]})
    _textbook(admin)
    return int(teacher.send("PUT", "/api/tagging/questions", {"items": items})["saved"])


def _textbook(admin: Http) -> None:
    """Two books cite the same points, and every point but one gets a short card."""
    for book, edition, volume, chapter, lessons in TEXTBOOKS:
        top = {"subject_id": "math", "edition": edition, "volume": volume}
        admin.send("POST", "/api/knowledge/textbook/nodes", {**top, "node_id": book, "node_type": "chapter", "title": chapter})
        for index, (title, points) in enumerate(lessons, 1):
            node_id = f"{book}-{index}"
            body = {**top, "node_id": node_id, "parent_id": book, "node_type": "lesson", "title": title, "sort_order": index}
            admin.send("POST", "/api/knowledge/textbook/nodes", body)
            admin.send("PUT", f"/api/knowledge/textbook/nodes/{node_id}/points", {"point_ids": list(points)})
    for point_id, kind, title, sections in CARDS:
        card_id = "card-" + point_id
        body = {
            "card_id": card_id,
            "card_type": kind,
            "subject_id": "math",
            "title": title,
            "point_ids": [point_id],
            "sections": [{"heading": heading, "body": text} for heading, text in sections],
        }
        admin.send("POST", "/api/knowledge/cards", body)
        admin.send("POST", f"/api/knowledge/cards/{card_id}/versions/1/approve", {})


def _page(number: int, rows: list[tuple]) -> dict:
    questions, answers = [], []
    for order, (_, kind, stem, answer, options) in enumerate(rows, start=1):
        key = f"{number}:{order}"
        questions.append(
            {
                "key": key, "section": "一", "number": str(order), "type": KINDS[kind], "structure": kind,
                "status": "confirmed", "stem": _fragments(stem),
                "options": [{"key": mark, "content": _fragments(text)} for mark, text in zip("ABCD", options)],
                "subquestions": [], "assets": [], "geometry": None,
            }
        )
        answers.append(
            {
                "contract": "k12-answer-draft", "contract_version": 1, "schema_version": 1, "ok": True, "reason": "",
                "question_key": key, "key": f"{key}:ocr:1", "origin": "ocr", "status": "confirmed", "applicable": True,
                "source": {"pdf_page": number}, "content": _fragments(answer), "parts": [], "assets": [],
            }
        )
    draft = {
        "contract": "k12-question-draft", "contract_version": 1, "schema_version": 1, "ok": True, "reason": "",
        "preface": "", "source": {"pdf_page": number}, "questions": questions,
    }
    return {"pdf_page": number, "role": "questions", "questions": draft, "answers": answers}


def _fragments(text: str) -> list[dict]:
    if "\\" in text or "^" in text:
        head, mark, tail = text.partition("：") if "：" in text else ("", "", text)
        found = [{"type": "text", "value": head + mark}] if head else []
        return found + [{"type": "math", "latex": tail.rstrip("。")}]
    return [{"type": "text", "value": text}]


def _students(admin: Http) -> list[dict]:
    rows = []
    for index, name in enumerate(STUDENTS, start=1):
        made = admin.send(
            "POST",
            "/api/students",
            {"external_id": f"demo{index:03d}", "name": name, "class_name": ROOMS[index % 2],
             "subject_ids": ["math"], "grade_code": 7, "auto_promote": True},
        )
        admin.send(
            "POST",
            "/api/admin/grants",
            {"teacher_id": ACTOR_TEACHER_ID, "student_id": made["student_id"], "subject_id": "math"},
        )
        rows.append(made)
    return rows


def _rounds(teacher: Http, students: list[dict], questions: list[dict], rng: random.Random) -> str:
    papers = graded = partial = waiting = 0
    for number, size in enumerate((6, 8, 5), start=1):
        chosen = rng.sample(questions, size)
        issued = teacher.send(
            "POST",
            "/api/practice/papers/batch",
            {"student_ids": [row["student_id"] for row in students], "subject_id": "math",
             "review_version_id": "rev-1", "template_id": "builtin-default", "operation_key": f"demo-r{number}",
             "paper_title": f"有理数周练 {number}",
             "items": [{"question_version_id": row["question_version_id"]} for row in chosen]},
        )
        for index, row in enumerate(issued["results"]):
            paper_id = row.get("paper_id")
            if not paper_id:
                raise SystemExit("SEED DEMO FAIL: batch " + json.dumps(row, ensure_ascii=False))
            papers += 1
            teacher.send("POST", f"/api/practice/papers/{paper_id}/handout", {})
            # Round 1 is finished, round 2 is mixed, round 3 has just gone out.
            if number == 3 or (number == 2 and index % 4 == 3):
                waiting += 1
                continue
            pages = teacher.send("GET", f"/api/practice/papers/{paper_id}/intake")["pages"]
            sent = pages[:1] if number == 2 and index % 4 == 2 else pages
            for page in sent:
                teacher.send(
                    "PUT",
                    f"/api/practice/papers/{paper_id}/pages/{page['page_no']}/intake?located_by=manual",
                    raw=_photo(rng),
                )
            if number == 2 and index % 4 == 1:
                continue
            orders = range(1, size + 1) if number == 1 else range(1, size // 2 + 1)
            for order in orders:
                verdict = rng.choices(("correct", "incorrect", "partial", "blank"), (68, 18, 9, 5))[0]
                teacher.send(
                    "PUT",
                    f"/api/practice/papers/{paper_id}/items/{order}/decision",
                    {"action": "manual", "verdict": verdict},
                )
            if number == 1:
                graded += 1
            else:
                partial += 1
    return f"papers={papers} graded={graded} partial={partial} waiting={waiting}"


def _teaching(teacher: Http, students: list[dict], questions: list[dict]) -> None:
    steps = [
        {"step_type": "note", "title": "复习引入", "public_body": "数轴上的点与有理数。", "teacher_note": "点名提问", "reveal_answer": False},
        {"step_type": "question", "title": "例题", "question_version_id": questions[0]["question_version_id"], "teacher_note": "", "reveal_answer": False},
    ]
    plan = teacher.send(
        "POST",
        "/api/practice/teaching/plans",
        {"subject_id": "math", "title": "绝对值第一课时", "plan_kind": "template", "scope": "teacher_private",
         "path_mode": "textbook", "steps": steps, "status": "active"},
    )
    course = teacher.send(
        "POST",
        "/api/practice/teaching/courses",
        {"subject_id": "math", "title": "周六提高小班", "student_ids": [row["student_id"] for row in students[:6]], "status": "active"},
    )
    teacher.send(
        "POST",
        "/api/practice/teaching/sessions",
        {"course_id": course["course_id"], "source_plan_id": plan["plan_id"], "title": "绝对值（一）",
         "scheduled_on": datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat(), "duration_minutes": 60},
    )


def _photo(rng: random.Random, width: int = 900, height: int = 1270) -> bytes:
    """A ruled page with random pen strokes. Unique bytes keep the ownership check quiet."""
    rows = [bytearray([248]) * width for _ in range(height)]
    for top in range(140, height - 60, 56):
        rows[top][60 : width - 60] = bytes([205]) * (width - 120)
    for line in range(150, height - 120, 112):
        x, y = 90, line + 24
        for _ in range(rng.randint(120, 420)):
            x += rng.randint(0, 3)
            y = max(line, min(line + 42, y + rng.randint(-4, 4)))
            if x > width - 90:
                break
            for dy in range(3):
                rows[y + dy][x : x + 3] = bytes([45]) * 3
    packed = zlib.compress(b"".join(b"\x00" + bytes(row) for row in rows), 6)
    head = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", head) + _chunk(b"IDAT", packed) + _chunk(b"IEND", b"")


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


if __name__ == "__main__":
    sys.exit(main())
