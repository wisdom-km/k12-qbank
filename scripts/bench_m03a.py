"""Reproducible M03-A baseline. Isolated synthetic PostgreSQL only.

The script refuses database names k12, k12_trial, and postgres, refuses any
password in the DSN, and only connects to 127.0.0.1:55433 databases whose
names start with k12_m03a_. It does not read student files or trial env.

Measurement, from docs/exec-plans/active/qbank-2026-12-13/08-defects-performance.md:
diagnostic SQL execute count is separate from end-to-end HTTP. HTTP is a fresh
uvicorn process: 1 cold request, 1 warmup that is not a sample, then N successes.
Failures are listed and are not dropped into the percentile. p50 and p95 use
rank = ceil(p * n) on the ascending successful timings (1-based). The old
95.7 percent / 11.7x figures are reference only.

Usage (from the repo root, project Python):
  python scripts/bench_m03a.py before --samples 30
  python scripts/bench_m03a.py after --samples 30
  python scripts/bench_m03a.py explain
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
import traceback
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SEED = 20261214
TEACHER = "teacher-m03a"
SUBJECT = "math"
OTHER_SUBJECT = "phys"
HOST = "127.0.0.1"
PORT_DB = 55433
STAMP = "2026-12-13T08:00:00+00:00"
WHEN = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
CYCLE = ("correct", "partial", "incorrect", "blank")
FORBIDDEN = frozenset({"k12", "k12_trial", "postgres"})
BENCH_DSN = f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03a_bench"
SCALE_DSN = {
    30: f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03a_n30",
    100: f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03a_n100",
    1000: f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03a_n1000",
}
CORE_FIELDS = (
    "paper_id",
    "student_id",
    "subject_id",
    "teacher_id",
    "status",
    "issued_on",
    "page_count",
    "batch_id",
    "grade_snapshot",
    "class_name_snapshot",
    "question_version_id",
    "answer_version_id",
    "paper_title",
)
QUESTIONS = (
    ("q1", "a1", "single_choice", "choice", "book-a", 2),
    ("q2", "a2", "fill_blank", "blank", "book-a", 3),
    ("q3", "a3", "solution", "worked", "book-a", 12),
    ("q4", "a4", "fill_blank", "blank", "book-a", 14),
    ("q5", "a5", "single_choice", "choice", "book-b", 2),
    ("q6", "a6", "composite", "composite", "book-b", 4),
    ("q7", "a7", "fill_blank", "blank", None, None),
    ("q8", "a8", "multiple_choice", "choice", "book-a", 5),
    ("q9", "a9", "solution", "worked", "book-a", 16),
)


def say(text: str) -> None:
    print(text, flush=True)


def database_name(dsn: str) -> str:
    return urllib.parse.urlparse(dsn).path.lstrip("/").split("/")[0]


def refuse_dsn(dsn: str) -> str:
    parsed = urllib.parse.urlparse(dsn)
    name = database_name(dsn).lower()
    if parsed.password:
        raise SystemExit("refused DSN: credentials are not allowed")
    if parsed.hostname not in {HOST, "localhost"} or parsed.port != PORT_DB:
        raise SystemExit("refused DSN: only 127.0.0.1:55433")
    if name in FORBIDDEN or name.startswith("k12_trial"):
        raise SystemExit("refused DSN: database name is forbidden")
    if not name.startswith("k12_m03a_"):
        raise SystemExit("refused DSN: database must start with k12_m03a_")
    return name


def percentile(values: list[float], fraction: float) -> float | None:
    """ceil(p * n), 1-based, on successes sorted ascending."""
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(fraction * len(ordered))
    rank = min(max(rank, 1), len(ordered))
    return ordered[rank - 1]


def canon(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(value: object) -> str:
    return hashlib.sha256(canon(value).encode("utf-8")).hexdigest()


def project_papers(body: object) -> list[dict[str, object]]:
    papers = body.get("papers", []) if isinstance(body, dict) else []
    rows = []
    for paper in papers:
        if not isinstance(paper, dict):
            continue
        rows.append({key: paper.get(key) for key in CORE_FIELDS})
    rows.sort(key=lambda row: str(row["paper_id"]))
    return rows


def git_sha() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def local_env(dsn: str, log_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(key, None)
    env["NO_PROXY"] = "127.0.0.1,localhost,::1"
    env["K12_ENV"] = "development"
    env["K12_PG_DSN"] = dsn
    env["K12_LOG_FILE"] = "0"
    env["K12_LOG_DIR"] = str(log_dir)
    env["K12_AI_PROVIDER"] = "mock"
    env["K12_RATE_LIMIT_LOGIN"] = "0"
    env["K12_SESSION_IDLE_MINUTES"] = "240"
    env["K12_SESSION_SECURE"] = "0"
    env.pop("K12_BOOTSTRAP_ADMIN_USERNAME", None)
    env.pop("K12_BOOTSTRAP_ADMIN_PASSWORD", None)
    env["PYTHONUNBUFFERED"] = "1"
    return env


class Counter:
    def __init__(self) -> None:
        self.n = 0
        self.seconds = 0.0
        self.enabled = False

    def reset(self) -> None:
        self.n = 0
        self.seconds = 0.0

    def hit(self, elapsed: float) -> None:
        if self.enabled:
            self.n += 1
            self.seconds += elapsed


class _Conn:
    def __init__(self, conn: object, counter: Counter) -> None:
        self._conn = conn
        self._counter = counter

    def execute(self, *args: object, **kwargs: object) -> object:
        started = time.perf_counter()
        try:
            return self._conn.execute(*args, **kwargs)  # type: ignore[attr-defined]
        finally:
            self._counter.hit(time.perf_counter() - started)

    def __getattr__(self, name: str) -> object:
        return getattr(self._conn, name)


class _PoolCM:
    def __init__(self, inner: object, counter: Counter) -> None:
        self._inner = inner
        self._counter = counter

    def __enter__(self) -> _Conn:
        return _Conn(self._inner.__enter__(), self._counter)  # type: ignore[attr-defined]

    def __exit__(self, exc_type: object, exc: object, tb: object) -> object:
        return self._inner.__exit__(exc_type, exc, tb)  # type: ignore[attr-defined]


def install_counter(pool: object, counter: Counter) -> None:
    original = pool.connection  # type: ignore[attr-defined]

    def connection(*args: object, **kwargs: object) -> _PoolCM:
        return _PoolCM(original(*args, **kwargs), counter)

    pool.connection = connection  # type: ignore[attr-defined]


def open_loop(dsn: str, log_dir: Path) -> object:
    refuse_dsn(dsn)
    os.environ.update(local_env(dsn, log_dir))
    from backend.bootstrap.pg_runtime import open_postgres

    return open_postgres()


def close_loop(loop: object) -> None:
    pool = getattr(loop, "identity", None)
    close = getattr(pool, "close", None)
    if close is not None:
        close()


def scalar(pool: object, statement: str, params: tuple[object, ...] = ()) -> object:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        row = conn.execute(statement, params).fetchone()
    return None if row is None else row[0]


def reset_data(pool: object) -> None:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        rows = conn.execute(
            """
            SELECT tablename FROM pg_tables
            WHERE schemaname = 'public' AND tablename <> 'schema_migrations'
            ORDER BY tablename
            """
        ).fetchall()
        if not rows:
            return
        names = ", ".join('"' + str(row[0]).replace('"', "") + '"' for row in rows)
        conn.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
        conn.commit()


def paper_count(pool: object) -> int:
    found = scalar(pool, "SELECT count(*) FROM papers")
    return int(found or 0)


def judged(kind: int, item_index: int) -> tuple[bool, bool]:
    """Return (has decision, needs_recheck) for a 0-based item on paper kind 1..3."""
    if kind == 1:
        return True, False
    if kind == 2:
        return item_index < 6, False
    if item_index >= 8:
        return False, False
    return True, item_index == 2


def intake_pages(kind: int) -> int:
    return {1: 9, 2: 4, 3: 7}[kind]


def expected_class() -> dict[str, int]:
    confirmed = correct = partial = incorrect = blank = 0
    for student in range(30):
        for kind in (1, 2, 3):
            for item in range(9):
                has, recheck = judged(kind, item)
                if not has or recheck:
                    continue
                confirmed += 1
                verdict = CYCLE[(student + item) % 4]
                if verdict == "correct":
                    correct += 1
                elif verdict == "partial":
                    partial += 1
                elif verdict == "blank":
                    blank += 1
                else:
                    incorrect += 1
    return {
        "student_total": 30,
        "expected_items": 810,
        "confirmed_items": confirmed,
        "correct_items": correct,
        "partial_items": partial,
        "incorrect_items": incorrect,
        "blank_items": blank,
        "expected_pages": 810,
        "received_pages": 20 * 30,
        "complete_paper_count": 30,
    }


def room_for(number: int) -> str:
    return "m3a" if number <= 15 else "m3b"


def snapshot_room(number: int) -> str:
    if number in {29, 30}:
        return "m3a"
    return room_for(number)


def _ok_or_stop(result: object, label: str) -> dict[str, object]:
    from backend.kernel.result import Ok

    if not isinstance(result, Ok):
        code = getattr(result, "code", "")
        raise SystemExit(f"{label} failed: {code}")
    body = result.value
    if not isinstance(body, dict):
        raise SystemExit(f"{label} did not return an object")
    return body


def seed_teacher(loop: object) -> None:
    from backend.bootstrap.synthetic import SYNTH_SECRET
    from backend.identity.application.synthetic_seed import seed_synthetic

    with loop.opener() as db:  # type: ignore[attr-defined]
        seed_synthetic(
            db,
            loop.deps,  # type: ignore[attr-defined]
            user_id=TEACHER,
            username=TEACHER,
            secret=SYNTH_SECRET,
            student_ids=(),
            subject_id=SUBJECT,
        )


def seed_people(loop: object) -> None:
    from backend.identity.domain.records import Grant, Student

    with loop.opener() as db:  # type: ignore[attr-defined]
        for number in range(1, 36):
            student_id = f"s{number:02d}"
            created = WHEN + timedelta(seconds=number)
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id=student_id,
                    external_id=f"e{number:02d}",
                    name=f"生{number:02d}",
                    grade="g7",
                    subject_id=SUBJECT,
                    status="active",
                    created_by=TEACHER,
                    created_at=created,
                    updated_at=created,
                    class_name=room_for(number) if number <= 30 else "m3a",
                    entry_grade_code=7,
                    entry_academic_year=2026,
                    enrolled_on=date(2026, 9, 1),
                    grade_offset=0,
                    auto_promote=True,
                )
            )
            if number <= 33:
                db.grants.insert(  # type: ignore[attr-defined]
                    Grant(
                        grant_id=f"g{number:02d}",
                        teacher_id=TEACHER,
                        student_id=student_id,
                        subject_id=SUBJECT,
                        granted_by=TEACHER,
                        granted_at=created,
                        revoked_at=created if number >= 31 else None,
                    )
                )


def seed_catalog(loop: object) -> None:
    from backend.catalog.domain.book_lesson import BookLesson
    from backend.catalog.domain.snapshot import ApprovalSnapshot

    loop.books.remember("book-a", SUBJECT)  # type: ignore[attr-defined]
    loop.books.remember("book-b", SUBJECT)  # type: ignore[attr-defined]
    loop.books.replace_lessons(  # type: ignore[attr-defined]
        "book-a",
        SUBJECT,
        (
            BookLesson(1, "第一章", None, 1, "有理数", 1, 10),
            BookLesson(2, "第二章", None, 2, "方程", 11, 20),
        ),
    )
    loop.books.replace_lessons(  # type: ignore[attr-defined]
        "book-b",
        SUBJECT,
        (BookLesson(1, "第一章", None, 1, "方程", 1, 8),),
    )
    for qid, aid, qtype, structure, book_id, page in QUESTIONS:
        options = ("甲", "乙") if structure == "choice" else ()
        loop.approvals.put(  # type: ignore[attr-defined]
            ApprovalSnapshot(
                question_version_id=qid,
                answer_version_id=aid,
                asset_ids=(),
                layout_template_id="tpl-m03a",
                question_approved=True,
                answer_approved=True,
                retired=False,
                subject_id=SUBJECT,
                stem=f"题干{qid}",
                answer_text=f"答案{qid}",
                type=qtype,
                structure=structure,
                options=options,
                book_id=book_id,
                pdf_page=page,
                difficulty="medium",
            )
        )


def _items(paper_id: str) -> tuple[object, ...]:
    from backend.practice.domain.item import ItemBox, PracticeItem

    rows = []
    for order, question in enumerate(QUESTIONS, start=1):
        qid, aid, qtype, structure, _book, _page = question
        rows.append(
            PracticeItem(
                paper_id=paper_id,
                order_no=order,
                question_version_id=qid,
                answer_version_id=aid,
                stem_text=f"题{order}",
                answer_text=f"答{order}",
                page_no=order,
                slot_no=1,
                slot_span=1,
                option_text="甲\n乙" if structure == "choice" else "",
                boxes=(ItemBox(1, order, 10.0, 20.0, 30.0, 8.0, "blank"),),
            )
        )
    return tuple(rows)


def _paper(paper_id: str, student_number: int, kind: int, subject_id: str) -> object:
    from backend.practice.domain.paper import Paper

    issued = {1: "2026-12-01", 2: "2026-12-08", 3: "2026-12-12"}[kind]
    title = {1: "有理数练习", 2: "方程练习", 3: "综合练习"}[kind]
    return Paper(
        paper_id=paper_id,
        teacher_id=TEACHER,
        student_id=f"s{student_number:02d}",
        subject_id=subject_id,
        question_version_id="q1",
        answer_version_id="a1",
        asset_ids=("asset-m03a",),
        layout_template_id="tpl-m03a",
        review_version_id="rv-m03a",
        file_id=f"pf{paper_id}",
        status="已发放",
        item_order=tuple(row[0] for row in QUESTIONS),
        file_checksum=f"pc{paper_id}",
        formula="",
        printed_external_id=f"e{student_number:02d}",
        slots_per_page=1,
        layout_kind="slots",
        issued_on=issued,
        paper_title=title,
        batch_id=f"b{kind}",
        grade_snapshot="g7",
        term_key="2026-1",
        class_name_snapshot=snapshot_room(student_number),
    )


def _write_paper(loop: object, paper: object, kind: int, student_index: int, pages: int) -> None:
    from backend.practice.domain.decision import TeacherDecision
    from backend.practice.domain.intake_page import IntakePage

    paper_id = str(paper.paper_id)  # type: ignore[attr-defined]
    writer = getattr(loop, "composed", None)
    if not hasattr(writer, "place_composed"):
        writer = loop.items  # type: ignore[attr-defined]
    writer.place_composed(paper, _items(paper_id))  # type: ignore[attr-defined]
    for item in range(9):
        has, recheck = judged(kind, item)
        if not has:
            continue
        order = item + 1
        loop.decisions.replace(  # type: ignore[attr-defined]
            TeacherDecision(
                decision_id=f"d{paper_id}o{order}",
                paper_id=paper_id,
                order_no=order,
                verdict=CYCLE[(student_index + item) % 4],
                source="manual",
                decided_by=TEACHER,
                decided_at=STAMP,
                needs_recheck=recheck,
                recheck_reason="page" if recheck else "",
                recheck_marked_at=STAMP if recheck else "",
            )
        )
    for page in range(1, pages + 1):
        loop.intake.place(  # type: ignore[attr-defined]
            IntakePage(
                intake_id=f"in{paper_id}p{page}",
                paper_id=paper_id,
                page_no=page,
                file_id=f"f{paper_id}p{page}",
                checksum=f"ck{paper_id}p{page}",
                uploaded_by=TEACHER,
                uploaded_at=STAMP,
                located_by="manual",
            ),
            replace=False,
        )


def seed_bench(loop: object, reseed: bool) -> None:
    pool = loop.identity
    current = paper_count(pool)
    if reseed:
        say("resetting bench data")
        reset_data(pool)
    elif current == 100:
        say("bench seed already present (100 papers)")
        return
    elif current != 0:
        raise SystemExit(f"bench paper count is {current}; pass --reseed to rebuild")
    say("seeding bench scenario A")
    seed_teacher(loop)
    seed_people(loop)
    seed_catalog(loop)
    for number in range(1, 31):
        for kind in (1, 2, 3):
            paper_id = f"p-s{number:02d}-{kind}"
            _write_paper(loop, _paper(paper_id, number, kind, SUBJECT), kind, number - 1, intake_pages(kind))
        if number % 10 == 0:
            say(f"  granted papers {number}/30")
    for number in range(31, 36):
        paper_id = f"p-s{number:02d}-x"
        _write_paper(loop, _paper(paper_id, number, 1, SUBJECT), 1, number - 1, 2)
    for number in range(1, 6):
        paper_id = f"p-s{number:02d}-z"
        _write_paper(loop, _paper(paper_id, number, 1, OTHER_SUBJECT), 1, number - 1, 2)
    from backend.practice.application.visible import visible_papers

    total = len(loop.practice.list_papers())  # type: ignore[attr-defined]
    visible = visible_papers(TEACHER, loop.auth, loop.practice)  # type: ignore[attr-defined]
    hidden = {paper.paper_id for paper in visible}
    if total != 100 or len(visible) != 90:
        raise SystemExit(f"seed visibility failed total={total} visible={len(visible)}")
    if "p-s31-x" in hidden or "p-s01-z" in hidden:
        raise SystemExit("unauthorized paper is visible")
    say("bench seed ok: 90 visible, 10 hidden")


def seed_scale(loop: object, target: int, reseed: bool) -> None:
    from backend.identity.domain.records import Grant, Student
    from backend.practice.application.visible import visible_papers
    from backend.practice.domain.decision import TeacherDecision
    from backend.practice.domain.intake_page import IntakePage
    from backend.practice.domain.item import ItemBox, PracticeItem
    from backend.practice.domain.paper import Paper

    pool = loop.identity
    current = paper_count(pool)
    expected = target + 5
    if reseed:
        say(f"resetting scale {target}")
        reset_data(pool)
    elif current == expected:
        say(f"scale seed already present ({target} visible)")
        return
    elif current != 0:
        raise SystemExit(f"scale paper count is {current}, want 0 or {expected}; pass --reseed")
    say(f"seeding scale {target}")
    seed_teacher(loop)

    with loop.opener() as db:  # type: ignore[attr-defined]
        db.students.insert(  # type: ignore[attr-defined]
            Student(
                student_id="sc1",
                external_id="esc1",
                name="规模生",
                grade="g7",
                subject_id=SUBJECT,
                status="active",
                created_by=TEACHER,
                created_at=WHEN,
                updated_at=WHEN,
                class_name="m3a",
                entry_grade_code=7,
                entry_academic_year=2026,
                enrolled_on=date(2026, 9, 1),
            )
        )
        db.grants.insert(  # type: ignore[attr-defined]
            Grant(
                grant_id="gsc1",
                teacher_id=TEACHER,
                student_id="sc1",
                subject_id=SUBJECT,
                granted_by=TEACHER,
                granted_at=WHEN,
            )
        )
    for number in range(1, target + 1):
        paper_id = f"sc{number:04d}"
        day = 1 + ((number - 1) % 28)
        issued = f"2026-11-{day:02d}"
        paper = Paper(
            paper_id=paper_id,
            teacher_id=TEACHER,
            student_id="sc1",
            subject_id=SUBJECT,
            question_version_id="q1",
            answer_version_id="a1",
            asset_ids=("asset-m03a",),
            layout_template_id="tpl-m03a",
            review_version_id="rv-m03a",
            file_id=f"pf{paper_id}",
            status="已发放",
            item_order=("q1", "q2"),
            file_checksum=f"pc{paper_id}",
            slots_per_page=1,
            layout_kind="slots",
            issued_on=issued,
            paper_title="规模卷",
            batch_id="bscale",
            grade_snapshot="g7",
            term_key="2026-1",
            class_name_snapshot="m3a",
        )
        items = tuple(
            PracticeItem(
                paper_id=paper_id,
                order_no=order,
                question_version_id="q1" if order == 1 else "q2",
                answer_version_id="a1" if order == 1 else "a2",
                stem_text=f"规模题{order}",
                answer_text=f"规模答{order}",
                page_no=order,
                boxes=(ItemBox(1, order, 10.0, 20.0, 30.0, 8.0, "blank"),),
            )
            for order in (1, 2)
        )
        loop.items.place_composed(paper, items)  # type: ignore[attr-defined]
        loop.intake.place(  # type: ignore[attr-defined]
            IntakePage(
                intake_id=f"in{paper_id}p1",
                paper_id=paper_id,
                page_no=1,
                file_id=f"f{paper_id}p1",
                checksum=f"ck{paper_id}p1",
                uploaded_by=TEACHER,
                uploaded_at=STAMP,
                located_by="manual",
            ),
            replace=False,
        )
        if number % 10 == 0:
            loop.decisions.replace(  # type: ignore[attr-defined]
                TeacherDecision(
                    decision_id=f"d{paper_id}o1",
                    paper_id=paper_id,
                    order_no=1,
                    verdict="correct",
                    source="manual",
                    decided_by=TEACHER,
                    decided_at=STAMP,
                    needs_recheck=True,
                    recheck_reason="page",
                    recheck_marked_at=STAMP,
                )
            )
        if number % 100 == 0:
            say(f"  scale papers {number}/{target}")
    for number in range(1, 6):
        paper_id = f"sx{number:02d}"
        paper = Paper(
            paper_id=paper_id,
            teacher_id=TEACHER,
            student_id="sc1",
            subject_id=OTHER_SUBJECT,
            question_version_id="q1",
            answer_version_id="a1",
            asset_ids=("asset-m03a",),
            layout_template_id="tpl-m03a",
            review_version_id="rv-m03a",
            file_id=f"pf{paper_id}",
            status="已发放",
            item_order=("q1",),
            file_checksum=f"pc{paper_id}",
            slots_per_page=1,
            layout_kind="slots",
            issued_on="2026-11-01",
            paper_title="无权卷",
            grade_snapshot="g7",
            class_name_snapshot="m3a",
        )
        loop.items.place_composed(  # type: ignore[attr-defined]
            paper,
            (
                PracticeItem(
                    paper_id=paper_id,
                    order_no=1,
                    question_version_id="q1",
                    answer_version_id="a1",
                    stem_text="无权题",
                    answer_text="无权答",
                    page_no=1,
                ),
            ),
        )
    visible = visible_papers(TEACHER, loop.auth, loop.practice)  # type: ignore[attr-defined]
    if len(visible) != target:
        raise SystemExit(f"scale visibility failed visible={len(visible)} target={target}")
    if any(paper.subject_id != SUBJECT for paper in visible):
        raise SystemExit("scale list leaked a non-math paper")
    say(f"scale seed ok: {target} visible")


def actor() -> object:
    from backend.identity.api import Actor

    return Actor(TEACHER, "teacher", TEACHER)


def run_class(loop: object, counter: Counter, **query: str) -> tuple[dict[str, object], dict[str, object]]:
    from backend.identity.application.run import execute
    from backend.practice.application.class_analytics import read_class_analytics

    def work(db: object) -> object:
        return read_class_analytics(
            actor(),
            loop.auth,  # type: ignore[attr-defined]
            loop.practice,  # type: ignore[attr-defined]
            loop.approvals,  # type: ignore[attr-defined]
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,  # type: ignore[attr-defined]
            decisions=loop.decisions,  # type: ignore[attr-defined]
            books=loop.books,  # type: ignore[attr-defined]
            group=query.get("group", ""),
            view=query.get("view", "current"),
            intake=loop.intake,  # type: ignore[attr-defined]
        )

    counter.reset()
    counter.enabled = True
    started = time.perf_counter()
    result = execute(loop.opener, work, loop.deps.logger, "m03a-class")  # type: ignore[attr-defined]
    elapsed = time.perf_counter() - started
    counter.enabled = False
    body = _ok_or_stop(result, "class analytics")
    stats = {"sql_execute": counter.n, "sql_seconds": round(counter.seconds, 6), "wall_seconds": round(elapsed, 6)}
    return body, stats


def run_history(loop: object, counter: Counter, student_id: str) -> tuple[object, dict[str, object]]:
    from backend.identity.application.run import execute
    from backend.kernel.result import Err, Ok
    from backend.practice.application.student_history import read_student_history

    def work(db: object) -> object:
        return read_student_history(
            actor(),
            student_id,
            loop.auth,  # type: ignore[attr-defined]
            loop.practice,  # type: ignore[attr-defined]
            loop.approvals,  # type: ignore[attr-defined]
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,  # type: ignore[attr-defined]
            decisions=loop.decisions,  # type: ignore[attr-defined]
            books=loop.books,  # type: ignore[attr-defined]
        )

    counter.reset()
    counter.enabled = True
    started = time.perf_counter()
    result = execute(loop.opener, work, loop.deps.logger, "m03a-history")  # type: ignore[attr-defined]
    elapsed = time.perf_counter() - started
    counter.enabled = False
    stats = {"sql_execute": counter.n, "sql_seconds": round(counter.seconds, 6), "wall_seconds": round(elapsed, 6)}
    if isinstance(result, Err):
        return result, stats
    if not isinstance(result, Ok):
        raise SystemExit("history returned an unknown result")
    return result.value, stats


def assert_class(body: dict[str, object]) -> None:
    summary = body.get("summary")
    if not isinstance(summary, dict):
        raise SystemExit("class summary missing")
    expected = expected_class()
    for key, value in expected.items():
        if summary.get(key) != value:
            raise SystemExit(f"class {key}={summary.get(key)} want {value}")
    say(
        "class check ok "
        f"students={summary['student_total']} confirmed={summary['confirmed_items']} "
        f"expected={summary['expected_items']}"
    )


def start_server(dsn: str, port: int, log_dir: Path) -> subprocess.Popen[str]:
    refuse_dsn(dsn)
    log_path = log_dir / "uvicorn.txt"
    handle = log_path.open("w", encoding="utf-8")
    launcher = (
        "import os, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "dsn = os.environ.pop('K12_PG_DSN', '')\n"
        "from backend.bootstrap.http_app import create_app\n"
        "if dsn:\n"
        "    os.environ['K12_PG_DSN'] = dsn\n"
        "app = create_app(persist=True, seed=False)\n"
        "import uvicorn\n"
        f"uvicorn.run(app, host='127.0.0.1', port={int(port)}, log_level='warning', access_log=False)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", launcher],
        cwd=ROOT,
        env=local_env(dsn, log_dir),
        stdout=handle,
        stderr=subprocess.STDOUT,
        text=True,
    )
    proc._m03a_log = handle  # type: ignore[attr-defined]
    return proc


def stop_server(proc: subprocess.Popen[str] | None) -> None:
    if proc is None:
        return
    handle = getattr(proc, "_m03a_log", None)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
    if handle is not None:
        handle.close()


def wait_ready(port: int, proc: subprocess.Popen[str], log_dir: Path) -> None:
    import httpx

    deadline = time.perf_counter() + 90
    last = ""
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            text = (log_dir / "uvicorn.txt").read_text(encoding="utf-8", errors="replace")
            raise SystemExit("uvicorn exited\n" + text[-2000:])
        try:
            response = httpx.get(f"http://{HOST}:{port}/health", timeout=2, trust_env=False)
            if response.status_code == 200:
                ready = httpx.get(f"http://{HOST}:{port}/health/ready", timeout=5, trust_env=False)
                if ready.status_code == 200:
                    return
                last = f"ready {ready.status_code}"
        except Exception as exc:  # noqa: BLE001 - startup probe
            last = type(exc).__name__
        time.sleep(0.4)
    text = (log_dir / "uvicorn.txt").read_text(encoding="utf-8", errors="replace")
    raise SystemExit(f"server did not become ready ({last})\n" + text[-2000:])


def login(port: int) -> object:
    import httpx

    from backend.bootstrap.synthetic import SYNTH_SECRET

    client = httpx.Client(base_url=f"http://{HOST}:{port}", timeout=300.0, trust_env=False)
    response = client.post("/api/login", json={"username": TEACHER, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        client.close()
        raise SystemExit(f"login failed status={response.status_code}")
    return client


def one_get(client: object, path: str) -> dict[str, object]:
    started = time.perf_counter()
    try:
        response = client.get(path)  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001 - sample failure stays in the report
        return {
            "path": path,
            "status": 0,
            "seconds": None,
            "bytes": 0,
            "error": type(exc).__name__,
            "body": None,
        }
    elapsed = time.perf_counter() - started
    body: object = None
    error = ""
    if response.status_code == 200:
        try:
            body = response.json()
        except Exception:  # noqa: BLE001
            error = "json"
    else:
        error = str(response.status_code)
    return {
        "path": path,
        "status": response.status_code,
        "seconds": round(elapsed, 6),
        "bytes": len(response.content),
        "error": error,
        "body": body,
    }


def summarize(cold: dict[str, object], rows: list[dict[str, object]], fingerprint: object | None) -> dict[str, object]:
    successes = [float(row["seconds"]) for row in rows if row["status"] == 200 and isinstance(row["seconds"], float)]
    failures = [
        {"status": row["status"], "error": row["error"], "seconds": row["seconds"]}
        for row in rows
        if row["status"] != 200
    ]
    hashes = []
    for row in rows:
        if row["status"] == 200 and row["body"] is not None and fingerprint is not None:
            hashes.append(fingerprint(row["body"]))
    cold_hash = None
    if cold["status"] == 200 and cold["body"] is not None and fingerprint is not None:
        cold_hash = fingerprint(cold["body"])
    byte_values = [int(row["bytes"]) for row in rows if row["status"] == 200]
    return {
        "cold_seconds": cold["seconds"],
        "cold_status": cold["status"],
        "cold_bytes": cold["bytes"],
        "cold_hash": cold_hash,
        "warmup_excluded": 1,
        "samples": len(rows),
        "successes": len(successes),
        "failures": len(failures),
        "failure_rows": failures,
        "p50_seconds": percentile(successes, 0.50),
        "p95_seconds": percentile(successes, 0.95),
        "min_seconds": min(successes) if successes else None,
        "max_seconds": max(successes) if successes else None,
        "bytes": byte_values[0] if byte_values else 0,
        "bytes_distinct": sorted(set(byte_values)),
        "sample_seconds": successes,
        "fingerprint": hashes[0] if hashes else None,
        "fingerprint_stable": len(set(hashes)) <= 1,
    }


def measure_path(client: object, path: str, samples: int, fingerprint: object | None, label: str) -> tuple[dict[str, object], object]:
    say(f"HTTP {label} cold")
    cold = one_get(client, path)
    say(f"  cold status={cold['status']} {cold['seconds']}s {cold['bytes']}B")
    if cold["status"] != 200:
        raise SystemExit(f"{label} cold failed status={cold['status']} error={cold['error']}")
    say(f"HTTP {label} warmup")
    one_get(client, path)
    rows = []
    for index in range(1, samples + 1):
        row = one_get(client, path)
        rows.append(row)
        say(f"  {label} {index}/{samples} status={row['status']} {row['seconds']}s")
    body = cold["body"] if cold["status"] == 200 else None
    return summarize(cold, rows, fingerprint), body


def simulate(client: object, profile: str, limit: int) -> dict[str, object]:
    """Count the requests one screen open makes. Legacy fans out; summary does not."""
    started = time.perf_counter()
    calls: list[dict[str, object]] = []

    def hit(path: str) -> dict[str, object]:
        row = one_get(client, path)
        calls.append({"path": path, "status": row["status"], "bytes": row["bytes"], "seconds": row["seconds"]})
        return row

    if profile == "legacy":
        listed = hit("/api/practice/papers")
        papers = listed["body"].get("papers", []) if isinstance(listed["body"], dict) else []
        ids = [str(paper.get("paper_id", "")) for paper in papers if isinstance(paper, dict)]
        for index, paper_id in enumerate(ids, start=1):
            hit(f"/api/practice/papers/{paper_id}/intake")
            if index % 100 == 0:
                say(f"  legacy intake {index}/{len(ids)}")
        shell = {"requests": 1 + len(ids), "intake_requests": len(ids)}
        grading = {"requests": 1 + len(ids), "intake_requests": len(ids)}
        hit("/api/students")
        intake = {"requests": 2 + len(ids), "intake_requests": len(ids)}
        paper_count = len(ids)
    else:
        badges = hit("/api/practice/papers?limit=1")
        page = hit(f"/api/practice/papers?limit={limit}")
        papers = page["body"].get("papers", []) if isinstance(page["body"], dict) else []
        first = ""
        if papers and isinstance(papers[0], dict):
            first = str(papers[0].get("paper_id", ""))
        hit("/api/students")
        intake_requests = 0
        if first:
            hit(f"/api/practice/papers/{first}/intake")
            intake_requests = 1
        shell = {"requests": 1, "intake_requests": 0, "badge_status": badges["status"]}
        grading = {"requests": 1, "intake_requests": 0}
        intake = {"requests": 2 + intake_requests, "intake_requests": intake_requests}
        paper_count = len(papers)
    intake_calls = sum(1 for row in calls if "/intake" in str(row["path"]) and "/papers/" in str(row["path"]))
    return {
        "profile": profile,
        "paper_rows_in_list_response": paper_count,
        "requests": len(calls),
        "bytes": sum(int(row["bytes"]) for row in calls),
        "seconds": round(time.perf_counter() - started, 6),
        "failures": sum(1 for row in calls if row["status"] != 200),
        "per_paper_intake_requests": intake_calls,
        "shell": shell,
        "grading": grading,
        "intake_panel": intake,
    }


def explain(dsn: str) -> list[dict[str, str]]:
    import psycopg

    refuse_dsn(dsn)
    statements = [
        ("papers_order", "EXPLAIN (ANALYZE, BUFFERS) SELECT paper_id FROM papers ORDER BY paper_id"),
        (
            "items_one_paper",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT order_no FROM practice_item WHERE paper_id = 'p-s01-1'",
        ),
        (
            "decisions_one_paper",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT order_no FROM teacher_decision WHERE paper_id = 'p-s01-1' AND voided_at IS NULL",
        ),
        (
            "intake_one_paper",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT page_no FROM intake_page WHERE paper_id = 'p-s01-1' AND superseded_at IS NULL",
        ),
        (
            "snapshot_one",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT question_version_id FROM approvals WHERE question_version_id = 'q1'",
        ),
        (
            "grant_one",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT grant_id FROM teacher_grants WHERE teacher_id = 'teacher-m03a' AND student_id = 's01' AND subject_id = 'math' AND revoked_at IS NULL",
        ),
        (
            "papers_for_students",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT paper_id FROM papers WHERE student_id = ANY(ARRAY['s01','s02']) ORDER BY paper_id",
        ),
        (
            "items_many",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT paper_id, order_no FROM practice_item WHERE paper_id = ANY(ARRAY['p-s01-1','p-s01-2']) ORDER BY paper_id, order_no",
        ),
        (
            "decisions_many",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT paper_id, order_no FROM teacher_decision WHERE paper_id = ANY(ARRAY['p-s01-1','p-s01-2']) AND voided_at IS NULL ORDER BY paper_id, order_no",
        ),
        (
            "intake_many",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT paper_id, page_no FROM intake_page WHERE paper_id = ANY(ARRAY['p-s01-1','p-s01-2']) AND superseded_at IS NULL",
        ),
        (
            "snapshots_many",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT question_version_id FROM approvals WHERE question_version_id = ANY(ARRAY['q1','q2'])",
        ),
        (
            "lessons_many",
            "EXPLAIN (ANALYZE, BUFFERS) SELECT book_id, lesson_order FROM book_lesson WHERE book_id = ANY(ARRAY['book-a','book-b']) ORDER BY book_id, lesson_order",
        ),
    ]
    found = []
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        for name, statement in statements:
            try:
                rows = conn.execute(statement).fetchall()
                found.append({"name": name, "plan": "\n".join(str(row[0]) for row in rows)})
            except Exception as exc:  # noqa: BLE001 - a missing table is recorded, not hidden
                conn.rollback()
                found.append({"name": name, "plan": f"ERROR {type(exc).__name__}: {exc}"})
    return found


def postgres_version(dsn: str) -> str:
    import psycopg

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        row = conn.execute("SELECT version()").fetchone()
    return "" if row is None else str(row[0])


def measure_bench(dsn: str, port: int, samples: int, log_dir: Path) -> dict[str, object]:
    loop = open_loop(dsn, log_dir)
    counter = Counter()
    install_counter(loop.identity, counter)
    try:
        class_runs = []
        class_body = None
        for index in range(1, 3):
            say(f"diagnostic class run {index}")
            body, stats = run_class(loop, counter)
            class_body = body
            class_runs.append(stats)
            say(f"  sql={stats['sql_execute']} wall={stats['wall_seconds']}s")
        assert_class(class_body or {})
        if class_runs[0]["sql_execute"] != class_runs[1]["sql_execute"]:
            say("diagnostic class counts differed; taking a third run")
            _body, stats = run_class(loop, counter)
            class_runs.append(stats)
        say("diagnostic history s01")
        history_body, history_stats = run_history(loop, counter, "s01")
        if not isinstance(history_body, dict):
            raise SystemExit("history s01 was not an object")
        summary = history_body.get("summary")
        if not isinstance(summary, dict) or summary.get("confirmed_items") != 22:
            raise SystemExit(f"history s01 confirmed={summary}")
        say(f"  history sql={history_stats['sql_execute']} wall={history_stats['wall_seconds']}s")
        say("diagnostic history revoked s31")
        revoked, revoked_stats = run_history(loop, counter, "s31")
        from backend.kernel.result import Err

        if not isinstance(revoked, Err) or revoked.code != "permission_denied":
            raise SystemExit("revoked student history was readable")
        say(f"  revoked sql={revoked_stats['sql_execute']} code=permission_denied")
        extra = {}
        for label, query in (
            ("snapshot_m3a", {"view": "snapshot", "group": "g7|m3a"}),
            ("current_m3b", {"view": "current", "group": "g7|m3b"}),
        ):
            say(f"diagnostic {label}")
            body, stats = run_class(loop, counter, **query)
            extra[label] = {"sql": stats, "fingerprint": sha256(body), "summary": body.get("summary")}
        fingerprints = {
            "class_default": sha256(class_body),
            "history_s01": sha256(history_body),
        }
    finally:
        close_loop(loop)

    proc = start_server(dsn, port, log_dir)
    client = None
    try:
        wait_ready(port, proc, log_dir)
        client = login(port)
        class_http, class_http_body = measure_path(
            client, "/api/practice/analytics/class", samples, sha256, "class"
        )
        if isinstance(class_http_body, dict):
            assert_class(class_http_body)
        history_http, history_http_body = measure_path(
            client, "/api/practice/students/s01/history", samples, sha256, "history-s01"
        )
        papers_http, papers_body = measure_path(
            client, "/api/practice/papers", samples, lambda body: sha256(project_papers(body)), "papers"
        )
        papers_page, _page_body = measure_path(
            client,
            "/api/practice/papers?limit=20",
            samples,
            lambda body: sha256(project_papers(body)),
            "papers-limit20",
        )
        shots = {}
        for label, path in (
            ("snapshot_m3a", "/api/practice/analytics/class?view=snapshot&group=g7%7Cm3a"),
            ("current_m3b", "/api/practice/analytics/class?view=current&group=g7%7Cm3b"),
            ("history_s29", "/api/practice/students/s29/history"),
            ("history_s31", "/api/practice/students/s31/history"),
        ):
            row = one_get(client, path)
            digest = None
            if row["status"] == 200 and row["body"] is not None:
                digest = sha256(row["body"])
            shots[label] = {"status": row["status"], "bytes": row["bytes"], "seconds": row["seconds"], "fingerprint": digest}
        say("simulate legacy screens on the bench paper set")
        legacy = simulate(client, "legacy", 20)
    finally:
        if client is not None:
            client.close()
        stop_server(proc)
    return {
        "diagnostic_class": class_runs,
        "diagnostic_history_s01": history_stats,
        "diagnostic_extra": extra,
        "fingerprints_diagnostic": fingerprints,
        "http_class": class_http,
        "http_history_s01": history_http,
        "http_papers": papers_http,
        "http_papers_limit20": papers_page,
        "shots": shots,
        "legacy_open": legacy,
        "class_summary": (class_body or {}).get("summary"),
        "history_s01_summary": history_body.get("summary") if isinstance(history_body, dict) else None,
        "papers_returned": papers_body.get("count") if isinstance(papers_body, dict) else None,
        "diagnostic_http_class_hash_equal": fingerprints["class_default"] == class_http.get("fingerprint"),
        "diagnostic_http_history_hash_equal": fingerprints["history_s01"] == history_http.get("fingerprint"),
    }


def measure_scale(target: int, port: int, samples: int, profile: str, log_dir: Path) -> dict[str, object]:
    dsn = SCALE_DSN[target]
    proc = start_server(dsn, port, log_dir)
    client = None
    try:
        wait_ready(port, proc, log_dir)
        client = login(port)
        full, full_body = measure_path(
            client, "/api/practice/papers", samples, lambda body: sha256(project_papers(body)), f"scale{target}-full"
        )
        paged, paged_body = measure_path(
            client,
            "/api/practice/papers?limit=20",
            samples,
            lambda body: sha256(project_papers(body)),
            f"scale{target}-limit20",
        )
        say(f"simulate {profile} open at {target}")
        opened = simulate(client, profile, 20)
    finally:
        if client is not None:
            client.close()
        stop_server(proc)
    returned = full_body.get("count") if isinstance(full_body, dict) else None
    paged_count = len(paged_body.get("papers", [])) if isinstance(paged_body, dict) else None
    if returned != target:
        raise SystemExit(f"scale {target} returned {returned}")
    return {
        "target": target,
        "full": full,
        "limit20": paged,
        "full_returned": returned,
        "limit20_returned": paged_count,
        "open": opened,
    }


def load_doc(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    found = json.loads(path.read_text(encoding="utf-8"))
    return found if isinstance(found, dict) else {}


def write_doc(path: Path, doc: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def self_check() -> None:
    if percentile(list(range(1, 31)), 0.95) != 29:
        raise SystemExit("p95 rank is wrong")
    if percentile(list(range(1, 31)), 0.50) != 15:
        raise SystemExit("p50 rank is wrong")
    for bad in (
        f"postgresql://postgres@{HOST}:{PORT_DB}/k12",
        f"postgresql://postgres@{HOST}:{PORT_DB}/k12_trial",
        f"postgresql://postgres@{HOST}:{PORT_DB}/postgres",
        f"postgresql://postgres:secret@{HOST}:{PORT_DB}/k12_m03a_bench",
        "postgresql://postgres@10.0.0.8:55433/k12_m03a_bench",
    ):
        try:
            refuse_dsn(bad)
        except SystemExit:
            continue
        raise SystemExit(f"DSN was not refused: {bad}")
    refuse_dsn(BENCH_DSN)
    say("self-check ok")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("before", "after", "explain", "self-check"))
    parser.add_argument("--only", choices=("a", "scale", "all"), default="all")
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--reseed", action="store_true")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--dsn", default="")
    args = parser.parse_args()
    if args.phase == "self-check":
        self_check()
        return
    if args.samples < 1:
        raise SystemExit("samples must be positive")
    if args.samples != 30:
        say(f"WARNING samples={args.samples} is not the official 30-sample run")
    log_dir = Path(os.environ.get("TEMP", ".")) / "m03a-bench-log"
    log_dir.mkdir(parents=True, exist_ok=True)
    os.environ.update(local_env(BENCH_DSN, log_dir))
    out = ROOT / "docs" / "evidence" / f"m03a-{args.phase}.json"
    if args.phase == "explain":
        doc = load_doc(out if out.exists() else ROOT / "docs" / "evidence" / "m03a-before.json")
        doc["explain"] = explain(args.dsn or BENCH_DSN)
        write_doc(ROOT / "docs" / "evidence" / "m03a-explain.json", doc)
        say("wrote explain")
        return
    doc = load_doc(out)
    doc.update(
        {
            "phase": args.phase,
            "seed": SEED,
            "commit": git_sha(),
            "python": sys.version,
            "platform": platform.platform(),
            "processor": platform.processor(),
            "postgres": postgres_version(BENCH_DSN),
            "percentile_rule": "sort successes ascending; rank = ceil(p * n), 1-based; failures listed separately",
            "reference_only": "先前 95.7% / 11.7 倍来自空题明细实验，只作对照，不作为本次结论",
            "samples_requested": args.samples,
            "client_profile": "legacy" if args.phase == "before" else "summary",
        }
    )
    profile = "legacy" if args.phase == "before" else "summary"
    if args.only in {"a", "all"}:
        dsn = args.dsn or BENCH_DSN
        refuse_dsn(dsn)
        loop = open_loop(dsn, log_dir)
        try:
            seed_bench(loop, args.reseed)
        finally:
            close_loop(loop)
        doc["scenario_a"] = measure_bench(dsn, args.port, args.samples, log_dir)
        doc["explain"] = explain(dsn)
        write_doc(out, doc)
        say(f"wrote scenario A to {out}")
    if args.only in {"scale", "all"}:
        scale: dict[str, object] = {}
        for target in (30, 100, 1000):
            loop = open_loop(SCALE_DSN[target], log_dir)
            try:
                seed_scale(loop, target, args.reseed)
            finally:
                close_loop(loop)
            scale[str(target)] = measure_scale(target, args.port, args.samples, profile, log_dir)
            doc["scale"] = scale
            write_doc(out, doc)
            say(f"wrote scale {target}")
    if args.phase == "after":
        before = load_doc(ROOT / "docs" / "evidence" / "m03a-before.json")
        doc["fingerprint_match"] = compare(before, doc)
        write_doc(out, doc)
        if doc["fingerprint_match"].get("ok") is not True:
            raise SystemExit("fingerprint mismatch")
    say(f"phase {args.phase} done")


def compare(before: dict[str, object], after: dict[str, object]) -> dict[str, object]:
    left = before.get("scenario_a") if isinstance(before.get("scenario_a"), dict) else {}
    right = after.get("scenario_a") if isinstance(after.get("scenario_a"), dict) else {}
    keys = ("class_default", "history_s01")
    checks = {}
    ok = True
    for key in keys:
        a = (left.get("fingerprints_diagnostic") or {}).get(key) if isinstance(left, dict) else None
        b = (right.get("fingerprints_diagnostic") or {}).get(key) if isinstance(right, dict) else None
        checks[key] = a == b and bool(a)
        ok = ok and checks[key]
    papers_a = ((left.get("http_papers") or {}) if isinstance(left, dict) else {}).get("fingerprint")
    papers_b = ((right.get("http_papers") or {}) if isinstance(right, dict) else {}).get("fingerprint")
    checks["papers_core"] = papers_a == papers_b and bool(papers_a)
    ok = ok and checks["papers_core"]
    return {"ok": ok, "checks": checks}


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
