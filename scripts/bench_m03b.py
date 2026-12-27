"""M03-B isolated PostgreSQL bench. Refuses k12, k12_trial, and postgres.

Connects only to 127.0.0.1:55433 databases whose names start with k12_m03b_.
A password in the DSN is refused. The maintenance database named postgres is
used only to CREATE DATABASE, and it is never migrated or measured.

Candidate indexes are created inside the measurement and dropped before the
script exits. An index is adopted only when the SQL the application actually
runs gets at least 50 percent faster and reads at least 50 percent fewer
shared buffers, the warm execution time was at least 2 ms, and the absolute
saving is at least 2 ms. A sort the HTTP path does in Python is recorded and
is not enough by itself. Write amplification above 25 percent with a small
read saving also rejects the index.

Usage (repo root, project Python):
  python scripts/bench_m03b.py
  python scripts/bench_m03b.py self-check
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import sys
import threading
import time
import traceback
import tracemalloc
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HOST = "127.0.0.1"
PORT_DB = 55433
PORT_HTTP = 8792
TEACHER = "teacher-m03a"
TEACHER_B = "teacher-m03b-b"
SUBJECT = "math"
FORBIDDEN = frozenset({"k12", "k12_trial", "postgres"})
BENCH = f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03b_bench"
HIST = f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03b_hist"
ADMIN = f"postgresql://postgres@{HOST}:{PORT_DB}/postgres"
JSON_PATH = ROOT / "docs" / "evidence" / "m03b-perf-and-comprehensive-2026-12-14.json"
MD_PATH = ROOT / "docs" / "evidence" / "m03b-perf-and-comprehensive-2026-12-14.md"
PAGE_RE = re.compile(rb"/Type /Page(?!s)")
EXEC_RE = re.compile(r"Execution Time: ([0-9.]+) ms")
PLAN_RE = re.compile(r"Planning Time: ([0-9.]+) ms")
HIT_RE = re.compile(r"shared hit=(\d+)")
READ_RE = re.compile(r"shared read=(\d+)")
WHEN = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
STAMP = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
OLD = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
CYCLE = ("correct", "partial", "incorrect", "blank")
NAME_BAIT = "NameBait"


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
    if not name.startswith("k12_m03b_"):
        raise SystemExit("refused DSN: database must start with k12_m03b_")
    return name


def redact(text: str) -> str:
    cleaned = text.replace(BENCH, "bench").replace(HIST, "hist").replace(ADMIN, "admin")
    return cleaned.replace("postgresql://", "dsn://")


def load_m03a() -> object:
    path = ROOT / "scripts" / "bench_m03a.py"
    spec = importlib.util.spec_from_file_location("bench_m03a_for_m03b", path)
    if spec is None or spec.loader is None:
        raise SystemExit("cannot load bench_m03a")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.refuse_dsn = refuse_dsn
    return module


def self_check(m03a: object) -> None:
    if m03a.percentile(list(range(1, 31)), 0.95) != 29:  # type: ignore[attr-defined]
        raise SystemExit("p95 rank is wrong")
    if m03a.percentile(list(range(1, 31)), 0.50) != 15:  # type: ignore[attr-defined]
        raise SystemExit("p50 rank is wrong")
    samples = (
        f"postgresql://postgres@{HOST}:{PORT_DB}/k12",
        f"postgresql://postgres@{HOST}:{PORT_DB}/k12_trial",
        f"postgresql://postgres@{HOST}:{PORT_DB}/postgres",
        f"postgresql://postgres@{HOST}:{PORT_DB}/k12_trial_demo",
        f"postgresql://postgres:secret@{HOST}:{PORT_DB}/k12_m03b_bench",
        "postgresql://postgres@10.0.0.8:55433/k12_m03b_bench",
        f"postgresql://postgres@{HOST}:{PORT_DB}/k12_m03a_bench",
    )
    for bad in samples:
        try:
            refuse_dsn(bad)
        except SystemExit:
            continue
        raise SystemExit("DSN was not refused")
    refuse_dsn(BENCH)
    refuse_dsn(HIST)
    say("self-check ok")


def admin_connect() -> object:
    parsed = urllib.parse.urlparse(ADMIN)
    if parsed.password or parsed.hostname not in {HOST, "localhost"} or parsed.port != PORT_DB:
        raise SystemExit("refused admin DSN")
    if database_name(ADMIN) != "postgres":
        raise SystemExit("refused admin DSN")
    import psycopg

    return psycopg.connect(ADMIN, autocommit=True, connect_timeout=5)


def recreate(name: str) -> None:
    if not re.fullmatch(r"k12_m03b_[a-z0-9_]+", name):
        raise SystemExit("refused database name")
    say(f"recreate {name}")
    conn = admin_connect()
    try:
        conn.execute(  # type: ignore[attr-defined]
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (name,),
        )
        conn.execute(f'DROP DATABASE IF EXISTS "{name}"')  # type: ignore[attr-defined]
        conn.execute(f'CREATE DATABASE "{name}"')  # type: ignore[attr-defined]
    finally:
        conn.close()  # type: ignore[attr-defined]


def file_dir() -> Path:
    path = Path(os.environ.get("TEMP", ".")) / "m03b-files"
    path.mkdir(parents=True, exist_ok=True)
    os.environ["K12_FILE_DIR"] = str(path)
    return path


def capture_logger() -> object:
    class _Capture:
        def __init__(self) -> None:
            self.events: list[object] = []

        def log(self, event: object) -> None:
            self.events.append(event)

    return _Capture()


def event_ms(logger: object, name: str) -> int | None:
    found = None
    for event in logger.events:  # type: ignore[attr-defined]
        if getattr(event, "event", "") == name:
            found = int(getattr(event, "duration_ms", 0))
    return found


def pdf_facts(payload: bytes, externals: tuple[str, ...], stems: tuple[str, ...]) -> dict[str, object]:
    pages = len(PAGE_RE.findall(payload))
    missing_ext = [item for item in externals if item.encode("ascii") not in payload]
    missing_stem = [item for item in stems if item.encode("ascii") not in payload]
    return {
        "pdf": payload.startswith(b"%PDF-"),
        "pages": pages,
        "qr_rectangles": b" re f" in payload,
        "page_label": b"page 1" in payload,
        "missing_externals": missing_ext,
        "missing_stems": missing_stem,
        "name_absent": NAME_BAIT.encode("ascii") not in payload,
        "internal_id_absent": b"p01" not in payload and b"stu1" not in payload,
        "han_name_absent": "姓名".encode("utf-8") not in payload,
        "bytes": len(payload),
    }


def require_pdf(facts: dict[str, object], min_pages: int) -> None:
    # Flow pages put 第 N 页 into a CJK subset, so the legacy ASCII "page 1" is absent.
    if not facts["pdf"] or not facts["qr_rectangles"]:
        raise SystemExit(f"pdf content failed: {facts}")
    if int(facts["pages"]) < min_pages:
        raise SystemExit(f"pdf pages {facts['pages']} < {min_pages}")
    if facts["missing_externals"] or facts["missing_stems"]:
        raise SystemExit(f"pdf identity failed: {facts}")
    if not facts["name_absent"] or not facts["internal_id_absent"] or not facts["han_name_absent"]:
        raise SystemExit("pdf leaked a name or internal id")


def snapshot_of(question_id: str, answer_id: str, stem: str) -> object:
    from backend.catalog.domain.snapshot import ApprovalSnapshot

    return ApprovalSnapshot(
        question_version_id=question_id,
        answer_version_id=answer_id,
        asset_ids=("asset-m03b",),
        layout_template_id="tpl-m03b",
        question_approved=True,
        answer_approved=True,
        retired=False,
        subject_id=SUBJECT,
        item_order=("sq1",),
        stem=stem,
        answer_text="1",
        type="fill_blank",
        structure="blank",
    )


def publish(loop: object, question_id: str, answer_id: str) -> None:
    from backend.catalog.domain.publication import Publication

    loop.publications.put(  # type: ignore[attr-defined]
        Publication(
            publication_id=f"pub-{question_id}",
            question_version_id=question_id,
            answer_version_id=answer_id,
            subject_id=SUBJECT,
            status="active",
            layout_template_id="builtin-default",
        )
    )


def seed_pdf_people(loop: object) -> None:
    from backend.bootstrap.synthetic import SYNTH_SECRET
    from backend.identity.application.synthetic_seed import seed_synthetic
    from backend.identity.domain.records import Grant, Student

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
        for number in range(1, 31):
            created = WHEN + timedelta(seconds=number)
            student_id = f"p{number:02d}"
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id=student_id,
                    external_id=f"e{number:02d}",
                    name=f"{NAME_BAIT}{number:02d}",
                    grade="g7",
                    subject_id=SUBJECT,
                    status="active",
                    created_by=TEACHER,
                    created_at=created,
                    updated_at=created,
                    class_name="m3a",
                    entry_grade_code=7,
                    entry_academic_year=2026,
                    enrolled_on=date(2026, 9, 1),
                    grade_offset=0,
                    auto_promote=True,
                )
            )
            db.grants.insert(  # type: ignore[attr-defined]
                Grant(
                    grant_id=f"gp{number:02d}",
                    teacher_id=TEACHER,
                    student_id=student_id,
                    subject_id=SUBJECT,
                    granted_by=TEACHER,
                    granted_at=created,
                )
            )


def open_students(
    loop: object,
    logger: object,
    student_ids: tuple[str, ...],
    question_ids: tuple[str, ...],
    request_id: str,
) -> tuple[object, ...]:
    from backend.kernel.result import Ok
    from backend.practice.adapters.pdf_page import StdPdf
    from backend.practice.application.batch_issue import open_batch_papers

    result = open_batch_papers(
        teacher_id=TEACHER,
        student_ids=student_ids,
        subject_id=SUBJECT,
        review_version_id="rev-m03b",
        question_version_ids=question_ids,
        qr_printed=True,
        external_id_of=lambda student_id: "e" + student_id[1:],
        template_id="builtin-default",
        approvals=loop.approvals,  # type: ignore[attr-defined]
        auth=loop.auth,  # type: ignore[attr-defined]
        store=loop.practice,  # type: ignore[attr-defined]
        items=loop.items,  # type: ignore[attr-defined]
        writer=loop.composed,  # type: ignore[attr-defined]
        files=loop.files,  # type: ignore[attr-defined]
        renderer=StdPdf(),
        logger=logger,  # type: ignore[arg-type]
        request_id=request_id,
        attempt_text="wrote 9",
        publications=loop.publications,  # type: ignore[attr-defined]
    )
    if not isinstance(result, Ok):
        raise SystemExit("open papers failed: " + str(getattr(result, "code", "")))
    return result.value


def merge_ids(loop: object, logger: object, paper_ids: tuple[str, ...]) -> tuple[bytes, float, int]:
    from backend.kernel.result import Ok
    from backend.practice.adapters.pdf_page import StdPdf
    from backend.practice.application.batch_issue import render_print_bundle

    tracemalloc.start()
    started = time.perf_counter()
    drawn = render_print_bundle(
        paper_ids=paper_ids,
        actor_teacher_id=TEACHER,
        auth=loop.auth,  # type: ignore[attr-defined]
        store=loop.practice,  # type: ignore[attr-defined]
        items=loop.items,  # type: ignore[attr-defined]
        renderer=StdPdf(),
        logger=logger,  # type: ignore[arg-type]
        request_id="m03b-merge",
    )
    elapsed = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if not isinstance(drawn, Ok):
        raise SystemExit("merge failed: " + str(getattr(drawn, "code", "")))
    payload = drawn.value
    if not isinstance(payload, bytes):
        raise SystemExit("merge did not return bytes")
    return payload, elapsed, int(peak)


def plant_images(loop: object, paper_id: str) -> dict[str, object]:
    from backend.practice.domain.intake_page import IntakePage

    stored: dict[str, bytes] = {}
    pages: dict[str, str] = {}
    for page_no, token in ((1, b"m03b-open-page"), (2, b"m03b-unseen-page")):
        payload = b"\xff\xd8" + token + b"\xff\xd9"
        digest = hashlib.sha256(payload).hexdigest()
        file_id = "file-" + digest[:16]
        loop.files.store_bytes(file_id, payload)  # type: ignore[attr-defined]
        placed = loop.intake.place(  # type: ignore[attr-defined]
            IntakePage(
                intake_id=f"in-m03b-p{page_no}",
                paper_id=paper_id,
                page_no=page_no,
                file_id=file_id,
                checksum=digest,
                uploaded_by=TEACHER,
                uploaded_at="2026-12-14T08:00:00+00:00",
                located_by="manual",
            ),
            replace=False,
        )
        stored[file_id] = payload
        pages[str(page_no)] = placed.intake_id
    from backend.practice.application.intake_photo import read_intake_image

    logger = capture_logger()
    started = time.perf_counter()
    found = read_intake_image(
        intake_id=str(pages["1"]),
        actor_id=TEACHER,
        actor_role="teacher",
        practice=loop.practice,  # type: ignore[attr-defined]
        auth=loop.auth,  # type: ignore[attr-defined]
        files=loop.files,  # type: ignore[attr-defined]
        intake=loop.intake,  # type: ignore[attr-defined]
        logger=logger,  # type: ignore[arg-type]
        request_id="m03b-image",
    )
    elapsed = time.perf_counter() - started
    from backend.kernel.result import Ok

    if not isinstance(found, Ok):
        raise SystemExit("image read failed: " + str(getattr(found, "code", "")))
    data, media = found.value
    open_id = next(iter(stored))
    # The first planted file is page 1 because dict preserves insertion order.
    page1_id = next(file_id for file_id, blob in stored.items() if blob.endswith(b"m03b-open-page\xff\xd9"))
    page2_id = next(file_id for file_id, blob in stored.items() if file_id != page1_id)
    if data != stored[page1_id] or media != "image/jpeg":
        raise SystemExit("image bytes changed")
    if loop.files.read(page1_id) != stored[page1_id] or loop.files.read(page2_id) != stored[page2_id]:  # type: ignore[attr-defined]
        raise SystemExit("stored image bytes changed")
    blob = " ".join(str(value) for event in logger.events for value in event.fields().values())  # type: ignore[attr-defined]
    if "e01" in blob or NAME_BAIT in blob or "p01" in blob:
        raise SystemExit("image log leaked an identity")
    return {
        "intake_id": pages["1"],
        "unseen_intake_id": pages["2"],
        "bytes": len(data),
        "media": media,
        "seconds": round(elapsed, 6),
        "fetched_pages": 1,
        "stored_pages": 2,
        "bytes_match": True,
        "page1_file": page1_id,
        "page2_file": page2_id,
        "page1": stored[page1_id].hex(),
        "page2": stored[page2_id].hex(),
        "unused": open_id,
    }


def measure_pdf(m03a: object, log_dir: Path) -> dict[str, object]:
    say("pdf: migrate bench database")
    loop = m03a.open_loop(BENCH, log_dir)  # type: ignore[attr-defined]
    try:
        seed_pdf_people(loop)
        pairs = (
            ("q-d1", "a-d1", "2x+3=7", "4x-1=3"),
            ("q-d2", "a-d2", "5x+2=12", "3x-6=0"),
            ("q-d3", "a-d3", "6x+1=13", "7x-4=3"),
            ("q-d4", "a-d4", "8x+2=18", "9x-5=4"),
            ("q-d5", "a-d5", "3x+8=14", "2x-7=1"),
        )
        for question_id, answer_id, stem, second in pairs:
            loop.approvals.put(snapshot_of(question_id, answer_id, stem))  # type: ignore[attr-defined]
            loop.approvals.put(snapshot_of(question_id + "b", answer_id + "b", second))  # type: ignore[attr-defined]
            publish(loop, question_id, answer_id)
            publish(loop, question_id + "b", answer_id + "b")
        loop.approvals.put(snapshot_of("q-b1", "a-b1", "8x+1=9"))  # type: ignore[attr-defined]
        loop.approvals.put(snapshot_of("q-b2", "a-b2", "9x-2=7"))  # type: ignore[attr-defined]
        publish(loop, "q-b1", "a-b1")
        publish(loop, "q-b2", "a-b2")
        five_ids: list[str] = []
        five_times: list[float] = []
        logger = capture_logger()
        say("pdf: 5 differentiated papers")
        for index, (question_id, _answer, stem, second) in enumerate(pairs, start=1):
            student_id = f"p{index:02d}"
            started = time.perf_counter()
            opened = open_students(loop, logger, (student_id,), (question_id, question_id + "b"), f"m03b-one-{index}")
            five_times.append(time.perf_counter() - started)
            paper = opened[0].paper
            single = loop.files.read(paper.file_id or "") or b""  # type: ignore[attr-defined]
            facts = pdf_facts(single, ("e" + student_id[1:],), (stem,))
            require_pdf(facts, 1)
            for other in pairs:
                if other[2] != stem and other[2].encode("ascii") in single:
                    raise SystemExit("single pdf contains another stem")
            five_ids.append(str(paper.paper_id))
        merge_logger = capture_logger()
        payload, merge_seconds, peak = merge_ids(loop, merge_logger, tuple(five_ids))
        five_facts = pdf_facts(payload, tuple(f"e{index:02d}" for index in range(1, 6)), tuple(row[2] for row in pairs))
        require_pdf(five_facts, 5)
        say("pdf: 30-student shared batch")
        batch_logger = capture_logger()
        started = time.perf_counter()
        batch = open_students(
            loop,
            batch_logger,
            tuple(f"p{index:02d}" for index in range(1, 31)),
            ("q-b1", "q-b2"),
            "m03b-batch-30",
        )
        batch_seconds = time.perf_counter() - started
        batch_ids = tuple(str(row.paper.paper_id) for row in batch)
        if len(batch_ids) != 30:
            raise SystemExit(f"batch opened {len(batch_ids)}")
        batch_merge_logger = capture_logger()
        batch_payload, batch_merge, batch_peak = merge_ids(loop, batch_merge_logger, batch_ids)
        batch_facts = pdf_facts(
            batch_payload,
            tuple(f"e{index:02d}" for index in range(1, 31)),
            ("8x+1=9", "9x-2=7"),
        )
        require_pdf(batch_facts, 30)
        image = plant_images(loop, five_ids[0])
    finally:
        m03a.close_loop(loop)  # type: ignore[attr-defined]
    say("pdf: HTTP bundle and one image")
    http = http_pdf(m03a, log_dir, five_ids, list(batch_ids), image)
    return {
        "five_open_seconds": [round(item, 6) for item in five_times],
        "five_open_total_seconds": round(sum(five_times), 6),
        "five_merge_seconds": round(merge_seconds, 6),
        "five_layout_ms": event_ms(merge_logger, "print_bundle_layout"),
        "five_draw_ms": event_ms(merge_logger, "print_bundle_draw"),
        "five_tracemalloc_peak_bytes": peak,
        "five_pdf": five_facts,
        "batch_open_seconds": round(batch_seconds, 6),
        "batch_merge_seconds": round(batch_merge, 6),
        "batch_layout_ms": event_ms(batch_merge_logger, "print_bundle_layout"),
        "batch_draw_ms": event_ms(batch_merge_logger, "print_bundle_draw"),
        "batch_tracemalloc_peak_bytes": batch_peak,
        "batch_pdf": batch_facts,
        "image": {key: value for key, value in image.items() if key not in {"page1", "page2"}},
        "http": http,
        "paper_ids_five": five_ids,
    }


def http_pdf(m03a: object, log_dir: Path, five_ids: list[str], batch_ids: list[str], image: dict[str, object]) -> dict[str, object]:
    import httpx

    from backend.bootstrap.synthetic import SYNTH_SECRET

    proc = m03a.start_server(BENCH, PORT_HTTP, log_dir)  # type: ignore[attr-defined]
    client = None
    try:
        m03a.wait_ready(PORT_HTTP, proc, log_dir)  # type: ignore[attr-defined]
        client = httpx.Client(base_url=f"http://{HOST}:{PORT_HTTP}", timeout=300.0, trust_env=False)
        signed = client.post("/api/login", json={"username": TEACHER, "secret": SYNTH_SECRET})
        if signed.status_code != 200:
            raise SystemExit(f"pdf login failed status={signed.status_code}")
        client.headers["X-K12-CSRF"] = str(signed.json().get("csrf_token", ""))
        five = timed_post(client, "/api/practice/papers/print-bundle", {"paper_ids": five_ids})
        batch = timed_post(client, "/api/practice/papers/print-bundle", {"paper_ids": batch_ids})
        if five["status"] != 200 or batch["status"] != 200:
            raise SystemExit(f"HTTP bundle status five={five['status']} batch={batch['status']}")
        if not five["body"].startswith(b"%PDF-") or not batch["body"].startswith(b"%PDF-"):
            raise SystemExit("HTTP bundle was not a PDF")
        started = time.perf_counter()
        photo = client.get(f"/api/practice/intake/{image['intake_id']}/image")
        photo_seconds = time.perf_counter() - started
        if photo.status_code != 200 or photo.content != bytes.fromhex(str(image["page1"])):
            raise SystemExit(f"HTTP image mismatch status={photo.status_code}")
        return {
            "five_seconds": five["seconds"],
            "five_bytes": len(five["body"]),
            "batch_seconds": batch["seconds"],
            "batch_bytes": len(batch["body"]),
            "image_seconds": round(photo_seconds, 6),
            "image_bytes_match": True,
            "image_requests": 1,
        }
    finally:
        if client is not None:
            client.close()
        m03a.stop_server(proc)  # type: ignore[attr-defined]


def timed_post(client: object, path: str, body: dict[str, object]) -> dict[str, object]:
    started = time.perf_counter()
    response = client.post(path, json=body)  # type: ignore[attr-defined]
    return {"seconds": round(time.perf_counter() - started, 6), "status": response.status_code, "body": response.content}


def measure_scenario(m03a: object, log_dir: Path, samples: int) -> dict[str, object]:
    from backend.kernel.result import Err

    say("scenario: reset and seed bench")
    loop = m03a.open_loop(BENCH, log_dir)  # type: ignore[attr-defined]
    counter = m03a.Counter()  # type: ignore[attr-defined]
    try:
        m03a.seed_bench(loop, True)  # type: ignore[attr-defined]
        m03a.install_counter(loop.identity, counter)  # type: ignore[attr-defined]
        class_body, class_stats = m03a.run_class(loop, counter)  # type: ignore[attr-defined]
        m03a.assert_class(class_body)  # type: ignore[attr-defined]
        history_body, history_stats = m03a.run_history(loop, counter, "s01")  # type: ignore[attr-defined]
        if not isinstance(history_body, dict):
            raise SystemExit("history s01 was not an object")
        summary = history_body.get("summary")
        if not isinstance(summary, dict) or summary.get("confirmed_items") != 22:
            raise SystemExit("history s01 fingerprint mismatch")
        revoked, revoked_stats = m03a.run_history(loop, counter, "s31")  # type: ignore[attr-defined]
        if not isinstance(revoked, Err) or revoked.code != "permission_denied":
            raise SystemExit("revoked history was readable")
        diag = {
            "class_sql": class_stats,
            "history_sql": history_stats,
            "revoked_sql": revoked_stats,
            "class_hash": m03a.sha256(class_body),  # type: ignore[attr-defined]
            "history_hash": m03a.sha256(history_body),  # type: ignore[attr-defined]
        }
    finally:
        m03a.close_loop(loop)  # type: ignore[attr-defined]
    say("scenario: HTTP samples")
    proc = m03a.start_server(BENCH, PORT_HTTP, log_dir)  # type: ignore[attr-defined]
    client = None
    try:
        m03a.wait_ready(PORT_HTTP, proc, log_dir)  # type: ignore[attr-defined]
        client = m03a.login(PORT_HTTP)  # type: ignore[attr-defined]
        paths = (
            ("class", "/api/practice/analytics/class", m03a.sha256),
            ("history_s01", "/api/practice/students/s01/history", m03a.sha256),
            ("papers_limit20", "/api/practice/papers?limit=20", lambda body: m03a.sha256(m03a.project_papers(body))),  # type: ignore[attr-defined]
            ("papers_missing", "/api/practice/papers?limit=20&intake_filter=missing", lambda body: m03a.sha256(m03a.project_papers(body))),  # type: ignore[attr-defined]
            ("papers_recheck", "/api/practice/papers?limit=20&intake_filter=recheck", lambda body: m03a.sha256(m03a.project_papers(body))),  # type: ignore[attr-defined]
        )
        http: dict[str, object] = {}
        bodies: dict[str, object] = {}
        for label, path, finger in paths:
            measured, body = m03a.measure_path(client, path, samples, finger, label)  # type: ignore[attr-defined]
            if measured["successes"] != samples or measured["failures"] or not measured["fingerprint_stable"]:
                raise SystemExit(f"{label} samples were not stable")
            http[label] = measured
            bodies[label] = body
        class_http = bodies["class"]
        if isinstance(class_http, dict):
            m03a.assert_class(class_http)  # type: ignore[attr-defined]
        history_http = bodies["history_s01"]
        if not isinstance(history_http, dict) or history_http.get("summary", {}).get("confirmed_items") != 22:
            raise SystemExit("HTTP history fingerprint mismatch")
        denied = m03a.one_get(client, "/api/practice/students/s31/history")  # type: ignore[attr-defined]
        if denied["status"] == 200:
            raise SystemExit("HTTP revoked history was readable")
        if http["class"]["fingerprint"] != diag["class_hash"] or http["history_s01"]["fingerprint"] != diag["history_hash"]:  # type: ignore[index]
            raise SystemExit("diagnostic and HTTP fingerprints differ")
    finally:
        if client is not None:
            client.close()
        m03a.stop_server(proc)  # type: ignore[attr-defined]
    say("scenario: concurrent writes after samples")
    concurrent = concurrent_writes(BENCH, "p-s01-1")
    return {
        "diagnostic": diag,
        "http": http,
        "revoked_http_status": denied["status"],
        "concurrent_writes": concurrent,
        "class_hash_equal": diag["class_hash"] == http["class"]["fingerprint"],  # type: ignore[index]
        "history_hash_equal": diag["history_hash"] == http["history_s01"]["fingerprint"],  # type: ignore[index]
    }


def seed_hist_people(loop: object) -> None:
    from backend.bootstrap.synthetic import SYNTH_SECRET
    from backend.identity.application.synthetic_seed import seed_synthetic
    from backend.identity.domain.records import Grant, Student

    with loop.opener() as db:  # type: ignore[attr-defined]
        for user_id in (TEACHER, TEACHER_B):
            seed_synthetic(
                db,
                loop.deps,  # type: ignore[attr-defined]
                user_id=user_id,
                username=user_id,
                secret=SYNTH_SECRET,
                student_ids=(),
                subject_id=SUBJECT,
            )
        for number in range(1, 46):
            created = WHEN + timedelta(seconds=number)
            if number == 41:
                room = "空班"
            elif 36 <= number <= 40 or number >= 43:
                room = "m3b"
            else:
                room = "m3a"
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id=f"s{number:02d}",
                    external_id=f"e{number:02d}",
                    name=f"n{number:02d}",
                    grade="g7",
                    subject_id=SUBJECT,
                    status="active",
                    created_by=TEACHER,
                    created_at=created,
                    updated_at=created,
                    class_name=room,
                    entry_grade_code=7,
                    entry_academic_year=2026,
                    enrolled_on=date(2026, 9, 1),
                    grade_offset=0,
                    auto_promote=True,
                )
            )
            if number <= 41:
                db.grants.insert(  # type: ignore[attr-defined]
                    Grant(
                        grant_id=f"ga{number:02d}",
                        teacher_id=TEACHER,
                        student_id=f"s{number:02d}",
                        subject_id=SUBJECT,
                        granted_by=TEACHER,
                        granted_at=created,
                    )
                )
            elif number == 42:
                db.grants.insert(  # type: ignore[attr-defined]
                    Grant(
                        grant_id="ga42",
                        teacher_id=TEACHER,
                        student_id="s42",
                        subject_id=SUBJECT,
                        granted_by=TEACHER,
                        granted_at=created,
                        revoked_at=created,
                    )
                )
            if number <= 10 or number >= 43:
                db.grants.insert(  # type: ignore[attr-defined]
                    Grant(
                        grant_id=f"gb{number:02d}",
                        teacher_id=TEACHER_B,
                        student_id=f"s{number:02d}",
                        subject_id=SUBJECT,
                        granted_by=TEACHER_B,
                        granted_at=created,
                    )
                )


def add_detail(bucket: dict[str, list[tuple[object, ...]]], paper_id: str, student: int, teacher: str, kind: int) -> None:
    issued = date(2026, 11, 1) + timedelta(days=int(paper_id[-4:]) % 28 if paper_id.startswith("h") else student)
    room = "m3a" if 36 <= student <= 40 else ("空班" if student == 41 else ("m3b" if student >= 36 else "m3a"))
    if student < 36:
        room = "m3a"
    if student == 41:
        room = "空班"
    snapshot = "m3a" if 36 <= student <= 40 else room
    bucket["papers"].append(
        (
            paper_id,
            teacher,
            f"s{student:02d}",
            SUBJECT,
            "q-h1",
            "a-h1",
            ["asset-h"],
            "tpl-h",
            "rv-h",
            f"pf{paper_id}",
            "已发放",
            ["q-h1", "q-h2", "q-h3"],
            f"pc{paper_id}",
            "",
            True,
            f"e{student:02d}",
            1,
            "slots",
            issued,
            f"title-{kind}",
            f"b{kind}",
            "g7",
            "2026-1",
            snapshot,
        )
    )
    for order in range(1, 4):
        bucket["items"].append((paper_id, order, f"q-h{order}", f"a-h{order}", f"t{order}", f"ans{order}", order))
        bucket["boxes"].append((paper_id, order, order))
        verdict = CYCLE[(student + order) % 4]
        recheck = kind == 2 and order == 1
        bucket["decisions"].append(
            (f"d{paper_id}o{order}", paper_id, order, verdict, teacher, STAMP, None, recheck, "page" if recheck else "", STAMP if recheck else None)
        )
    bucket["decisions"].append((f"v{paper_id}o1", paper_id, 1, "incorrect", teacher, OLD, OLD, False, "", None))
    current_pages = (1,) if kind == 1 else (1, 2, 3)
    for page in current_pages:
        file_id = f"f{paper_id}p{page}c"
        bucket["files"].append((file_id, f"c{paper_id}p{page}c"))
        bucket["intake"].append((f"i{paper_id}p{page}c", paper_id, page, file_id, teacher, STAMP, None, None))
    old_file = f"f{paper_id}p1s"
    bucket["files"].append((old_file, f"c{paper_id}p1s"))
    bucket["intake"].append((f"i{paper_id}p1s", paper_id, 1, old_file, teacher, OLD, OLD, OLD))


def seed_hist_rows(dsn: str) -> dict[str, int]:
    refuse_dsn(dsn)
    bucket: dict[str, list[tuple[object, ...]]] = {key: [] for key in ("papers", "items", "boxes", "files", "intake", "decisions")}
    number = 0
    for student in range(1, 41):
        for _slot in range(25):
            add_detail(bucket, f"h{number:04d}", student, TEACHER, number % 3)
            number += 1
    for student in (43, 44, 45):
        for slot in (1, 2):
            add_detail(bucket, f"b-s{student}-{slot}", student, TEACHER_B, 0)
    if number != 1000:
        raise SystemExit(f"hist papers {number}")
    import psycopg

    started = time.perf_counter()
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO files (file_id, purpose, checksum) VALUES (%s, 'intake', %s)
                    """,
                    bucket["files"],
                )
                cur.executemany(
                    """
                    INSERT INTO papers (
                        paper_id, teacher_id, student_id, subject_id, question_version_id, answer_version_id,
                        asset_ids, layout_template_id, review_version_id, file_id, status, item_order,
                        file_checksum, formula, qr_printed, printed_external_id, slots_per_page, layout_kind,
                        issued_on, paper_title, batch_id, grade_snapshot, term_key, class_name_snapshot
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s
                    )
                    """,
                    bucket["papers"],
                )
                cur.executemany(
                    """
                    INSERT INTO practice_item (
                        paper_id, order_no, question_version_id, answer_version_id,
                        stem_text, answer_text, page_no
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    bucket["items"],
                )
                cur.executemany(
                    """
                    INSERT INTO practice_item_box (paper_id, order_no, box_no, page_no, x, y, w, h, kind)
                    VALUES (%s, %s, 1, %s, 10, 20, 30, 8, 'blank')
                    """,
                    bucket["boxes"],
                )
                cur.executemany(
                    """
                    INSERT INTO intake_page (
                        intake_id, paper_id, page_no, file_id, uploaded_by, uploaded_at,
                        located_by, superseded_at, archived_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'manual', %s, %s)
                    """,
                    bucket["intake"],
                )
                cur.executemany(
                    """
                    INSERT INTO teacher_decision (
                        decision_id, paper_id, order_no, verdict, source, decided_by, decided_at,
                        voided_at, needs_recheck, recheck_reason, recheck_marked_at
                    ) VALUES (%s, %s, %s, %s, 'manual', %s, %s, %s, %s, %s, %s)
                    """,
                    bucket["decisions"],
                )
    say(f"hist rows inserted in {time.perf_counter() - started:.3f}s")
    with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
        conn.execute("ANALYZE papers, practice_item, practice_item_box, intake_page, teacher_decision, teacher_grants, files, students")
        counts = {
            "papers_a": one_value(conn, "SELECT count(*) FROM papers WHERE teacher_id = %s", (TEACHER,)),
            "papers_b": one_value(conn, "SELECT count(*) FROM papers WHERE teacher_id = %s", (TEACHER_B,)),
            "items": one_value(conn, "SELECT count(*) FROM practice_item"),
            "intake": one_value(conn, "SELECT count(*) FROM intake_page"),
            "intake_current": one_value(conn, "SELECT count(*) FROM intake_page WHERE superseded_at IS NULL"),
            "decisions": one_value(conn, "SELECT count(*) FROM teacher_decision"),
            "decisions_voided": one_value(conn, "SELECT count(*) FROM teacher_decision WHERE voided_at IS NOT NULL"),
            "recheck": one_value(conn, "SELECT count(*) FROM teacher_decision WHERE needs_recheck AND voided_at IS NULL"),
            "empty_class": one_value(conn, "SELECT count(*) FROM students WHERE class_name = %s", ("空班",)),
            "revoked_grants": one_value(conn, "SELECT count(*) FROM teacher_grants WHERE revoked_at IS NOT NULL"),
            "class_changed_papers": one_value(
                conn,
                """
                SELECT count(*) FROM papers p
                JOIN students s ON s.student_id = p.student_id
                WHERE p.teacher_id = %s AND p.class_name_snapshot = 'm3a' AND s.class_name = 'm3b'
                """,
                (TEACHER,),
            ),
        }
    if counts["papers_a"] != 1000 or counts["papers_b"] != 6 or counts["empty_class"] != 1:
        raise SystemExit(f"hist counts mismatch: {counts}")
    if counts["class_changed_papers"] != 125 or counts["revoked_grants"] != 1 or counts["recheck"] <= 0:
        raise SystemExit(f"hist scenario mismatch: {counts}")
    return counts


def one_value(conn: object, sql: str, params: tuple[object, ...] = ()) -> int:
    row = conn.execute(sql, params).fetchone()  # type: ignore[attr-defined]
    return 0 if row is None else int(row[0])


def fetch_ids(dsn: str) -> dict[str, list[str]]:
    refuse_dsn(dsn)
    import psycopg

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        students = [
            str(row[0])
            for row in conn.execute(
                """
                SELECT student_id FROM teacher_grants
                WHERE teacher_id = %s AND revoked_at IS NULL
                ORDER BY student_id
                """,
                (TEACHER,),
            ).fetchall()
        ]
        papers = [
            str(row[0])
            for row in conn.execute(
                "SELECT paper_id FROM papers WHERE teacher_id = %s ORDER BY paper_id",
                (TEACHER,),
            ).fetchall()
        ]
    if len(papers) != 1000 or len(students) != 41:
        raise SystemExit(f"authorized ids papers={len(papers)} students={len(students)}")
    return {"students": students, "papers": papers}


def parse_plan(text: str) -> dict[str, object]:
    exec_match = EXEC_RE.search(text)
    plan_match = PLAN_RE.search(text)
    shared_hit = sum(int(item) for item in HIT_RE.findall(text))
    shared_read = sum(int(item) for item in READ_RE.findall(text))
    return {
        "exec_ms": None if exec_match is None else float(exec_match.group(1)),
        "plan_ms": None if plan_match is None else float(plan_match.group(1)),
        "shared_hit": shared_hit,
        "shared_read": shared_read,
        "shared": shared_hit + shared_read,
    }


def explain_one(conn: object, sql: str, params: tuple[object, ...]) -> dict[str, object]:
    runs = []
    text = ""
    for _ in range(2):
        rows = conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params).fetchall()  # type: ignore[attr-defined]
        text = "\n".join(str(row[0]) for row in rows)
        runs.append(parse_plan(text))
    return {"cold": runs[0], "warm": runs[1], "plan": text}


def index_sizes(conn: object) -> list[dict[str, object]]:
    rows = conn.execute(  # type: ignore[attr-defined]
        """
        SELECT c.relname, pg_relation_size(c.oid)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind = 'i'
        ORDER BY c.relname
        """
    ).fetchall()
    return [{"name": str(row[0]), "bytes": int(row[1])} for row in rows]


def explain_suite(dsn: str) -> dict[str, object]:
    refuse_dsn(dsn)
    ids = fetch_ids(dsn)
    import psycopg

    statements = {
        "papers_student_by_id": (
            "SELECT paper_id FROM papers WHERE student_id = ANY(%s) ORDER BY paper_id",
            (ids["students"],),
            "app",
        ),
        "papers_student_by_issued": (
            "SELECT paper_id FROM papers WHERE student_id = ANY(%s) ORDER BY issued_on DESC, paper_id DESC",
            (ids["students"],),
            "sort_not_in_sql",
        ),
        "papers_teacher_issued": (
            "SELECT paper_id FROM papers WHERE teacher_id = %s ORDER BY issued_on DESC, paper_id DESC",
            (TEACHER,),
            "sort_not_in_sql",
        ),
        "intake_current": (
            "SELECT paper_id, page_no FROM intake_page WHERE paper_id = ANY(%s) AND superseded_at IS NULL",
            (ids["papers"],),
            "app",
        ),
        "intake_open": (
            """
            SELECT paper_id, page_no FROM intake_page
            WHERE paper_id = ANY(%s) AND superseded_at IS NULL AND archived_at IS NULL
            """,
            (ids["papers"],),
            "observed",
        ),
        "decisions_current": (
            """
            SELECT paper_id, order_no FROM teacher_decision
            WHERE paper_id = ANY(%s) AND voided_at IS NULL
            ORDER BY paper_id, order_no
            """,
            (ids["papers"],),
            "app",
        ),
        "grants_one": (
            """
            SELECT grant_id FROM teacher_grants
            WHERE teacher_id = %s AND student_id = %s AND subject_id = %s AND revoked_at IS NULL
            """,
            (TEACHER, "s01", SUBJECT),
            "app",
        ),
        "grants_active": (
            """
            SELECT grant_id FROM teacher_grants
            WHERE teacher_id = %s AND student_id = ANY(%s) AND subject_id = %s AND revoked_at IS NULL
            """,
            (TEACHER, ids["students"], SUBJECT),
            "observed",
        ),
        "grants_by_student": (
            "SELECT grant_id FROM teacher_grants WHERE student_id = ANY(%s) AND revoked_at IS NULL",
            (ids["students"],),
            "observed",
        ),
        "items_many": (
            """
            SELECT paper_id, order_no FROM practice_item
            WHERE paper_id = ANY(%s)
            ORDER BY paper_id, order_no
            """,
            (ids["papers"],),
            "app",
        ),
    }
    candidates = (
        (
            "m03b_papers_student_issued",
            "CREATE INDEX m03b_papers_student_issued ON papers (student_id, issued_on DESC, paper_id DESC)",
            ("papers_student_by_id", "papers_student_by_issued"),
            "papers",
        ),
        (
            "m03b_papers_teacher_issued",
            "CREATE INDEX m03b_papers_teacher_issued ON papers (teacher_id, issued_on DESC, paper_id DESC)",
            ("papers_teacher_issued",),
            "papers",
        ),
        (
            "m03b_intake_open",
            """
            CREATE INDEX m03b_intake_open ON intake_page (paper_id, page_no)
            WHERE superseded_at IS NULL AND archived_at IS NULL
            """,
            ("intake_current", "intake_open"),
            "intake_page",
        ),
        (
            "m03b_grants_student",
            "CREATE INDEX m03b_grants_student ON teacher_grants (student_id) WHERE revoked_at IS NULL",
            ("grants_one", "grants_active", "grants_by_student"),
            "teacher_grants",
        ),
    )
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("SET statement_timeout = '60s'")
        baseline_sizes = index_sizes(conn)
        baseline = {name: explain_one(conn, sql, params) for name, (sql, params, _kind) in statements.items()}
        experiments = []
        for name, create_sql, related, table in candidates:
            say(f"explain candidate {name}")
            conn.execute(create_sql)
            conn.execute(f"ANALYZE {table}")
            size = one_value(conn, "SELECT pg_relation_size(%s::regclass)", (name,))
            after = {item: explain_one(conn, statements[item][0], statements[item][1]) for item in related}
            conn.execute(f"DROP INDEX {name}")
            experiments.append({"name": name, "bytes": size, "after": after, "related": list(related)})
        conn.rollback()
    write_amp = write_amplification(dsn)
    lock = lock_wait(dsn)
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        leftover = one_value(conn, "SELECT count(*) FROM pg_indexes WHERE indexname LIKE %s", ("m03b_%",))
    if leftover:
        raise SystemExit("candidate index left behind")
    decision = decide(statements, baseline, experiments, write_amp)
    return {
        "authorized_students": len(ids["students"]),
        "authorized_papers": len(ids["papers"]),
        "baseline_index_sizes": baseline_sizes,
        "baseline": {name: {"cold": row["cold"], "warm": row["warm"], "plan": row["plan"]} for name, row in baseline.items()},
        "kinds": {name: kind for name, (_sql, _params, kind) in statements.items()},
        "experiments": experiments,
        "write_amplification": write_amp,
        "lock_wait": lock,
        "decision": decision,
    }


def write_amplification(dsn: str) -> dict[str, object]:
    refuse_dsn(dsn)
    import psycopg
    papers = []
    items = []
    for index in range(80):
        paper_id = f"w{index:03d}"
        papers.append(
            (
                paper_id,
                TEACHER,
                "s01",
                SUBJECT,
                "q-h1",
                "a-h1",
                ["asset-h"],
                "tpl-h",
                "rv-h",
                f"pf{paper_id}",
                "已发放",
                ["q-h1"],
                f"pc{paper_id}",
                "",
                False,
                "e01",
                1,
                "slots",
                date(2026, 12, 1),
                "w",
                "bw",
                "g7",
                "2026-1",
                "m3a",
            )
        )
        for order in range(1, 4):
            items.append((paper_id, order, "q-h1", "a-h1", "t", "a", order))
    indexes = (
        "CREATE INDEX m03b_papers_student_issued ON papers (student_id, issued_on DESC, paper_id DESC)",
        "CREATE INDEX m03b_papers_teacher_issued ON papers (teacher_id, issued_on DESC, paper_id DESC)",
        """
        CREATE INDEX m03b_intake_open ON intake_page (paper_id, page_no)
        WHERE superseded_at IS NULL AND archived_at IS NULL
        """,
        "CREATE INDEX m03b_grants_student ON teacher_grants (student_id) WHERE revoked_at IS NULL",
    )

    def once(conn: object) -> float:
        started = time.perf_counter()
        try:
            with conn.transaction():  # type: ignore[attr-defined]
                with conn.cursor() as cur:  # type: ignore[attr-defined]
                    cur.executemany(
                        """
                        INSERT INTO papers (
                            paper_id, teacher_id, student_id, subject_id, question_version_id, answer_version_id,
                            asset_ids, layout_template_id, review_version_id, file_id, status, item_order,
                            file_checksum, formula, qr_printed, printed_external_id, slots_per_page, layout_kind,
                            issued_on, paper_title, batch_id, grade_snapshot, term_key, class_name_snapshot
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s
                        )
                        """,
                        papers,
                    )
                    cur.executemany(
                        """
                        INSERT INTO practice_item (
                            paper_id, order_no, question_version_id, answer_version_id,
                            stem_text, answer_text, page_no
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        items,
                    )
                raise _Rollback()
        except _Rollback:
            return time.perf_counter() - started

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        without_first = once(conn)
        without_second = once(conn)
        for statement in indexes:
            conn.execute(statement)
        with_first = once(conn)
        with_second = once(conn)
        for name in (
            "m03b_papers_student_issued",
            "m03b_papers_teacher_issued",
            "m03b_intake_open",
            "m03b_grants_student",
        ):
            conn.execute(f"DROP INDEX IF EXISTS {name}")
        conn.commit()
    base = without_second
    extra = with_second
    ratio = None if base <= 0 else round(extra / base, 4)
    return {
        "rows": 80,
        "items": 240,
        "without_seconds": [round(without_first, 6), round(without_second, 6)],
        "with_candidate_indexes_seconds": [round(with_first, 6), round(with_second, 6)],
        "warm_ratio": ratio,
        "note": "both timings insert then roll back; the second run is the warm sample",
    }


class _Rollback(Exception):
    """Abort the write-amplification transaction without keeping rows."""


def lock_wait(dsn: str) -> dict[str, object]:
    import psycopg
    from psycopg.errors import LockNotAvailable

    holder = psycopg.connect(dsn, connect_timeout=5)
    waiter = psycopg.connect(dsn, connect_timeout=5)
    created = False
    error = ""
    waited = 0.0
    try:
        holder.execute("BEGIN")
        holder.execute("LOCK TABLE papers IN SHARE UPDATE EXCLUSIVE MODE")
        waiter.execute("BEGIN")
        waiter.execute("SET lock_timeout = '500ms'")
        started = time.perf_counter()
        try:
            waiter.execute("CREATE INDEX m03b_lock_probe ON papers (student_id)")
            created = True
        except LockNotAvailable as exc:
            error = type(exc).__name__
        waited = time.perf_counter() - started
        waiter.rollback()
        holder.rollback()
    finally:
        holder.close()
        waiter.close()
    with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
        conn.execute("DROP INDEX IF EXISTS m03b_lock_probe")
        left = one_value(conn, "SELECT count(*) FROM pg_indexes WHERE indexname = 'm03b_lock_probe'")
    return {
        "lock": "SHARE UPDATE EXCLUSIVE",
        "statement": "CREATE INDEX on papers",
        "lock_timeout_ms": 500,
        "waited_seconds": round(waited, 6),
        "blocked": not created,
        "error": error,
        "index_left": left != 0,
    }


def gains(before: dict[str, object], after: dict[str, object]) -> dict[str, object]:
    before_ms = float(before["exec_ms"] or 0)
    after_ms = float(after["exec_ms"] or 0)
    before_shared = int(before["shared"])
    after_shared = int(after["shared"])
    time_drop = 0.0 if before_ms <= 0 else 1 - after_ms / before_ms
    buffer_drop = 0.0 if before_shared <= 0 else 1 - after_shared / before_shared
    save = before_ms - after_ms
    significant = before_ms >= 2 and save >= 2 and time_drop >= 0.5 and buffer_drop >= 0.5
    return {
        "before_ms": before_ms,
        "after_ms": after_ms,
        "save_ms": round(save, 3),
        "time_drop": round(time_drop, 4),
        "before_shared": before_shared,
        "after_shared": after_shared,
        "buffer_drop": round(buffer_drop, 4),
        "significant": significant,
    }


def decide(statements: dict[str, tuple[str, tuple[object, ...], str]], baseline: dict[str, dict[str, object]], experiments: list[dict[str, object]], write_amp: dict[str, object]) -> dict[str, object]:
    rows = []
    adopted: list[str] = []
    for experiment in experiments:
        related = []
        for name in experiment["related"]:
            kind = statements[name][2]
            before = baseline[name]["warm"]
            after = experiment["after"][name]["warm"]  # type: ignore[index]
            if not isinstance(before, dict) or not isinstance(after, dict):
                continue
            item = {"query": name, "kind": kind, **gains(before, after)}
            related.append(item)
            if kind == "app" and item["significant"]:
                adopted.append(str(experiment["name"]))
        rows.append({"name": experiment["name"], "bytes": experiment["bytes"], "queries": related})
    ratio = write_amp.get("warm_ratio")
    write_reject = isinstance(ratio, float) and ratio > 1.25
    unique = []
    for name in adopted:
        if name not in unique:
            unique.append(name)
    if write_reject:
        reason = "候选索引的暖写耗时比无索引高过 25%，读取侧又没有达到采纳线，不落地。"
        if unique:
            reason = "应用 SQL 有读取收益，但四个候选一起的暖写耗时放大超过 25%，不落地。"
        unique = []
    elif unique:
        reason = "应用 SQL 的暖执行时间和共享缓冲读取同时下降至少一半，且绝对节省不少于 2 ms。"
    else:
        reason = "现有索引或顺序扫描已经覆盖这些查询。新增索引的暖执行节省不足 2 ms，或没有同时把时间和共享缓冲读取降到一半以下。按无证据不加索引，保持 V001–V032。"
    return {"adopt": unique, "migration": "V033" if unique else "V032", "reason": reason, "candidates": rows, "write_rejected": write_reject}


def measure_hist_http(m03a: object, log_dir: Path, samples: int) -> dict[str, object]:
    say("hist: HTTP list samples")
    proc = m03a.start_server(HIST, PORT_HTTP, log_dir)  # type: ignore[attr-defined]
    client = None
    try:
        m03a.wait_ready(PORT_HTTP, proc, log_dir)  # type: ignore[attr-defined]
        client = m03a.login(PORT_HTTP)  # type: ignore[attr-defined]
        paths = (
            ("limit20", "/api/practice/papers?limit=20"),
            ("missing", "/api/practice/papers?limit=20&intake_filter=missing"),
            ("recheck", "/api/practice/papers?limit=20&intake_filter=recheck"),
        )
        http = {}
        cold_totals = {}
        for label, path in paths:
            measured, body = m03a.measure_path(  # type: ignore[attr-defined]
                client,
                path,
                samples,
                lambda item: m03a.sha256(m03a.project_papers(item)),  # type: ignore[attr-defined]
                "hist-" + label,
            )
            if measured["successes"] != samples or measured["failures"] or not measured["fingerprint_stable"]:
                raise SystemExit(f"hist {label} samples were not stable")
            if not isinstance(body, dict) or body.get("count") != 20:
                raise SystemExit(f"hist {label} page size {None if not isinstance(body, dict) else body.get('count')}")
            http[label] = measured
            cold_totals[label] = body.get("total")
        if cold_totals.get("limit20") != 1000 or not cold_totals.get("missing") or not cold_totals.get("recheck"):
            raise SystemExit(f"hist totals {cold_totals}")
        ids: list[str] = []
        offset = 0
        while True:
            row = m03a.one_get(client, f"/api/practice/papers?limit=100&offset={offset}")  # type: ignore[attr-defined]
            if row["status"] != 200 or not isinstance(row["body"], dict):
                raise SystemExit("hist id walk failed")
            page = row["body"]["papers"]
            ids.extend(str(paper.get("paper_id", "")) for paper in page if isinstance(paper, dict))
            if not row["body"].get("has_more"):
                break
            offset += 100
        if len(ids) != 1000 or len(set(ids)) != 1000 or any(item.startswith("b-s") for item in ids):
            raise SystemExit(f"hist authorization walk failed count={len(ids)}")
        denied = m03a.one_get(client, "/api/practice/students/s43/history")  # type: ignore[attr-defined]
        if denied["status"] == 200:
            raise SystemExit("teacher A read a student granted only to teacher B")
    finally:
        if client is not None:
            client.close()
        m03a.stop_server(proc)  # type: ignore[attr-defined]
    return {"http": http, "totals": cold_totals, "visible_ids": len(ids), "foreign_hidden": True, "other_teacher_history_status": denied["status"]}


def concurrent_writes(dsn: str, paper_id: str) -> dict[str, object]:
    refuse_dsn(dsn)
    import psycopg

    errors: list[str] = []
    timings: list[float] = []
    barrier = threading.Barrier(4)

    def worker(index: int) -> None:
        try:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                barrier.wait(timeout=10)
                started = time.perf_counter()
                with conn.transaction():
                    for step in range(10):
                        file_id = f"fcw{index}{step}"
                        conn.execute(
                            "INSERT INTO files (file_id, purpose, checksum) VALUES (%s, 'intake', %s)",
                            (file_id, f"k{index}{step}{paper_id[-2:]}"),
                        )
                        conn.execute(
                            """
                            INSERT INTO intake_page (
                                intake_id, paper_id, page_no, file_id, uploaded_by, uploaded_at, located_by, superseded_at
                            ) VALUES (%s, %s, 1, %s, %s, %s, 'manual', %s)
                            """,
                            (f"cw{index}{step}", paper_id, file_id, TEACHER, STAMP, STAMP),
                        )
                timings.append(time.perf_counter() - started)
        except Exception as exc:  # noqa: BLE001 - the bench records the worker failure
            errors.append(type(exc).__name__)

    started = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(index,)) for index in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    wall = time.perf_counter() - started
    with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
        inserted = one_value(conn, "SELECT count(*) FROM intake_page WHERE intake_id LIKE %s", ("cw%",))
        conn.execute("DELETE FROM intake_page WHERE intake_id LIKE %s", ("cw%",))
        conn.execute("DELETE FROM files WHERE file_id LIKE %s", ("fcw%",))
        left = one_value(conn, "SELECT count(*) FROM intake_page WHERE intake_id LIKE %s", ("cw%",))
    return {
        "threads": 4,
        "inserts_each": 10,
        "inserted": inserted,
        "deleted_after": left == 0,
        "wall_seconds": round(wall, 6),
        "worker_seconds": [round(item, 6) for item in timings],
        "errors": errors,
        "note": "ran after the percentile samples and then deleted the extra rows",
    }


def slim(measured: dict[str, object]) -> dict[str, object]:
    return {
        "cold_seconds": measured.get("cold_seconds"),
        "p50_seconds": measured.get("p50_seconds"),
        "p95_seconds": measured.get("p95_seconds"),
        "min_seconds": measured.get("min_seconds"),
        "max_seconds": measured.get("max_seconds"),
        "successes": measured.get("successes"),
        "failures": measured.get("failures"),
        "failure_rows": measured.get("failure_rows"),
        "fingerprint_stable": measured.get("fingerprint_stable"),
        "bytes": measured.get("bytes"),
    }


def write_json(doc: dict[str, object]) -> None:
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = JSON_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(JSON_PATH)


def fmt(value: object) -> str:
    if isinstance(value, float):
        return f"{value:.6f}"
    if value is None:
        return "-"
    return str(value)


def render_md(doc: dict[str, object]) -> str:
    pdf = doc["pdf"]
    scenario = doc["scenario"]
    hist = doc["hist"]
    explain = doc["explain"]
    decision = explain["decision"]
    lines = [
        "# M03-B 隔离性能与综合回归 2026-12-14",
        "",
        "测量在隔离 PostgreSQL 16 容器 `k12-m03b-pg`（127.0.0.1:55433，trust）上完成。数据库只有 `k12_m03b_bench` 和 `k12_m03b_hist`。脚本拒绝 `k12`、`k12_trial`、`postgres`、任何带口令的 DSN，以及非本机 55433。名为 postgres 的库只用来 CREATE DATABASE，没有迁移，也没有被测量。",
        "",
        f"父提交 `{doc['commit']}`。工作区包含尚未提交的 M03-B 改动。样本规则：成功样本升序，名次为 ceil(p × n)（从 1 计）；失败单独列出，不进入分位。冷请求 1 次，预热 1 次不计入，然后 {doc['samples']} 次。",
        "",
        "## PERF-05 / PERF-07 PDF 与原图",
        "",
        "5 人异卷是五次单人出卷再合并。30 人是一次共享题单的批量出卷再合并。HTTP 时间是整段 POST，服务端会再次排版并合并，不是把已经生成的字节原样转发。公式以 ASCII 题干进入版面。二维码是矩形指令，不是明文。flow 页眉「第 N 页 / 共 N 页」走中文字体子集，页数用 PDF 的 /Type /Page 计数核对。",
        "",
        "| 段 | 5 人异卷 | 30 人批量 |",
        "| --- | --- | --- |",
        f"| 单卷或批量生成秒 | {fmt(pdf['five_open_total_seconds'])} | {fmt(pdf['batch_open_seconds'])} |",
        f"| 合并秒 | {fmt(pdf['five_merge_seconds'])} | {fmt(pdf['batch_merge_seconds'])} |",
        f"| 排版日志毫秒 | {pdf['five_layout_ms']} | {pdf['batch_layout_ms']} |",
        f"| 绘制日志毫秒 | {pdf['five_draw_ms']} | {pdf['batch_draw_ms']} |",
        f"| tracemalloc 峰值字节 | {pdf['five_tracemalloc_peak_bytes']} | {pdf['batch_tracemalloc_peak_bytes']} |",
        f"| PDF 页数 | {pdf['five_pdf']['pages']} | {pdf['batch_pdf']['pages']} |",
        f"| HTTP POST 秒 | {fmt(pdf['http']['five_seconds'])} | {fmt(pdf['http']['batch_seconds'])} |",
        "",
        f"原图：进程内只读当前页，耗时 {fmt(pdf['image']['seconds'])} 秒，字节与落盘一致。未读的第 2 页字节仍在。HTTP 只请求了 1 个 image 地址，耗时 {fmt(pdf['http']['image_seconds'])} 秒，返回字节与原图一致。日志不含学号、姓名或内部学生编号。",
        "",
        "## PERF-08 三十人场景",
        "",
        "种子与 M03-A 相同：30 名在册学生 × 3 卷 × 9 题，另有撤权、转班和待复核。空班在千卷库，不在这 30 人库，避免改变班级合计。并发写入在分位样本之后，插完即删。",
        "",
        f"诊断与 HTTP 指纹一致：班级 {scenario['class_hash_equal']}，学情 {scenario['history_hash_equal']}。撤权学情 HTTP 状态 {scenario['revoked_http_status']}。",
        "",
        "| 路径 | 冷秒 | p50 | p95 | 成功 | 失败 | 指纹稳定 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for label, measured in scenario["http"].items():
        lines.append(
            f"| {label} | {fmt(measured['cold_seconds'])} | {fmt(measured['p50_seconds'])} | {fmt(measured['p95_seconds'])} | {measured['successes']} | {measured['failures']} | {measured['fingerprint_stable']} |"
        )
    lines.extend(
        [
            "",
            f"并发写入：{scenario['concurrent_writes']['threads']} 线程 × {scenario['concurrent_writes']['inserts_each']} 行，墙钟 {fmt(scenario['concurrent_writes']['wall_seconds'])} 秒，错误 {scenario['concurrent_writes']['errors'] or '无'}。",
            "",
            "## PERF-04 千卷 EXPLAIN 与索引决策",
            "",
            f"授权学生 {explain['authorized_students']} 人，授权卷 {explain['authorized_papers']} 份。EXPLAIN 使用这两份完整名单，不是两个 ID 的小探测。每个语句跑两次，决策看第二次（暖）。",
            "",
            "采纳线：应用正在执行的 SQL，暖执行时间原本不少于 2 ms，绝对节省不少于 2 ms，并且时间和共享缓冲读取（shared hit + shared read）都至少下降 50%。HTTP 在 Python 里按 issued_on 排序，所以只改善这条排序、不改善应用 SQL 的索引不算证据。四个候选一起做了 80 卷 × 3 题的插入后回滚；暖写放大超过 25% 也拒绝。锁探针是 `SHARE UPDATE EXCLUSIVE` 对 `CREATE INDEX`，lock_timeout 500 ms。",
            "",
            f"决策：保持 {decision['migration']}。{decision['reason']}",
            "",
            "| 查询 | 用途 | 暖毫秒 | 暖共享缓冲 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for name, row in explain["baseline"].items():
        warm = row["warm"]
        lines.append(f"| {name} | {explain['kinds'][name]} | {fmt(warm['exec_ms'])} | {warm['shared']} |")
    lines.extend(["", "| 候选 | 字节 | 相关应用查询是否过线 |", "| --- | --- | --- |"])
    for candidate in decision["candidates"]:
        passed = [item["query"] for item in candidate["queries"] if item["kind"] == "app" and item["significant"]]
        lines.append(f"| {candidate['name']} | {candidate['bytes']} | {passed or '否'} |")
    write_amp = explain["write_amplification"]
    lock = explain["lock_wait"]
    lines.extend(
        [
            "",
            f"写放大暖样本：无候选索引 {fmt(write_amp['without_seconds'][1])} 秒，四个候选同时在 {fmt(write_amp['with_candidate_indexes_seconds'][1])} 秒，比值 {write_amp['warm_ratio']}。",
            f"锁等待：blocked={lock['blocked']}，等待 {fmt(lock['waited_seconds'])} 秒，错误 {lock['error'] or '-'}，探针索引残留 {lock['index_left']}。",
            "",
            "候选索引在测量结束后已删除。完整计划文本在同目录 JSON 的 `explain.baseline.*.plan` 和 `explain.experiments`。",
            "",
            "## PERF-08 千卷列表",
            "",
            f"库内老师 A 的卷 {hist['counts']['papers_a']}，老师 B 独占卷 {hist['counts']['papers_b']}，空班学生 {hist['counts']['empty_class']}，撤权授权 {hist['counts']['revoked_grants']}，转班卷 {hist['counts']['class_changed_papers']}，待复核当前结论 {hist['counts']['recheck']}。",
            "",
            "| 筛选 | 冷秒 | p50 | p95 | 成功 | 失败 | 命中总数 |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for label, measured in hist["http"]["http"].items():
        lines.append(
            f"| {label} | {fmt(measured['cold_seconds'])} | {fmt(measured['p50_seconds'])} | {fmt(measured['p95_seconds'])} | {measured['successes']} | {measured['failures']} | {hist['http']['totals'][label]} |"
        )
    lines.extend(
        [
            "",
            f"limit=100 走完可见卷 {hist['http']['visible_ids']} 份，老师 B 的卷号没有出现。老师 B 独占学生的学情状态 {hist['http']['other_teacher_history_status']}。",
            f"千卷库并发写入在样本之后：墙钟 {fmt(hist['concurrent_writes']['wall_seconds'])} 秒，插入 {hist['concurrent_writes']['inserted']} 行后已删除。",
            "",
            "本报告不把班级页 2 秒、单次操作 1 秒或页面切换 100 毫秒写成验收线。它们只是规格里的参照。",
            "",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    phase = sys.argv[1] if len(sys.argv) > 1 else "all"
    m03a = load_m03a()
    if phase == "self-check":
        self_check(m03a)
        return
    if phase != "all":
        raise SystemExit("phase must be all or self-check")
    self_check(m03a)
    samples = 30
    log_dir = Path(os.environ.get("TEMP", ".")) / "m03b-bench-log"
    log_dir.mkdir(parents=True, exist_ok=True)
    directory = file_dir()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(key, None)
    os.environ["NO_PROXY"] = "127.0.0.1,localhost,::1"
    os.environ["PYTHONUNBUFFERED"] = "1"
    try:
        recreate("k12_m03b_bench")
        recreate("k12_m03b_hist")
        pdf = measure_pdf(m03a, log_dir)
        scenario = measure_scenario(m03a, log_dir, samples)
        say("hist: migrate and seed")
        loop = m03a.open_loop(HIST, log_dir)  # type: ignore[attr-defined]
        try:
            seed_hist_people(loop)
        finally:
            m03a.close_loop(loop)  # type: ignore[attr-defined]
        counts = seed_hist_rows(HIST)
        explain = explain_suite(HIST)
        if explain["decision"]["adopt"]:
            write_json({"commit": m03a.git_sha(), "tree": "uncommitted M03-B working tree", "explain": explain, "pdf": pdf, "scenario": scenario})  # type: ignore[attr-defined]
            raise SystemExit("index rule passed; stop and add V033 before quoting HTTP numbers: " + str(explain["decision"]["adopt"]))
        hist_http = measure_hist_http(m03a, log_dir, samples)
        hist_concurrent = concurrent_writes(HIST, "h0000")
        doc = {
            "commit": m03a.git_sha(),  # type: ignore[attr-defined]
            "tree": "uncommitted M03-B working tree",
            "samples": samples,
            "python": sys.version,
            "platform": platform.platform(),
            "postgres": m03a.postgres_version(HIST),  # type: ignore[attr-defined]
            "pdf": pdf,
            "scenario": scenario,
            "hist": {"counts": counts, "http": hist_http, "concurrent_writes": hist_concurrent},
            "explain": explain,
        }
        write_json(doc)
        MD_PATH.write_text(render_md(doc), encoding="utf-8")
        say(f"wrote {MD_PATH.name}")
        say("decision " + doc["explain"]["decision"]["migration"])  # type: ignore[index]
    finally:
        shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        say(redact(traceback.format_exc()))
        raise SystemExit(1)
