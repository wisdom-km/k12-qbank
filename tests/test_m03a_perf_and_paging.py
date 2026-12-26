"""M03-A locks batch class totals, paper-list paging, and the SQL execute cap.

The PostgreSQL case skips unless K12_PG_DSN is set. It builds a private
database and drops it. It does not truncate the caller's database.
"""

from __future__ import annotations

import importlib.util
import os
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit, urlunsplit

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import SYNTH_SECRET
from backend.kernel.result import Err, Ok
from backend.practice.application.class_analytics import read_class_analytics
from backend.practice.application.student_history import read_student_history

ACTOR = SimpleNamespace(role="teacher", user_id="teacher-m03a")
LOCK_DB = "k12_m03a_lock"
SQL_CAP = 88
_BENCH = None


class _Counter:
    def __init__(self) -> None:
        self.n = 0
        self.enabled = False

    def reset(self) -> None:
        self.n = 0

    def hit(self) -> None:
        if self.enabled:
            self.n += 1


class _Conn:
    def __init__(self, conn: object, counter: _Counter) -> None:
        self._conn = conn
        self._counter = counter

    def execute(self, *args: object, **kwargs: object) -> object:
        try:
            return self._conn.execute(*args, **kwargs)  # type: ignore[attr-defined]
        finally:
            self._counter.hit()

    def __getattr__(self, name: str) -> object:
        return getattr(self._conn, name)


class _PoolCM:
    def __init__(self, inner: object, counter: _Counter) -> None:
        self._inner = inner
        self._counter = counter

    def __enter__(self) -> _Conn:
        return _Conn(self._inner.__enter__(), self._counter)  # type: ignore[attr-defined]

    def __exit__(self, exc_type: object, exc: object, tb: object) -> object:
        return self._inner.__exit__(exc_type, exc, tb)  # type: ignore[attr-defined]


def _bench() -> object:
    global _BENCH
    if _BENCH is not None:
        return _BENCH
    path = Path(__file__).resolve().parents[1] / "scripts" / "bench_m03a.py"
    spec = importlib.util.spec_from_file_location("bench_m03a_seed", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("bench script is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _BENCH = module
    return module


def _seed(loop: object) -> None:
    bench = _bench()
    bench.seed_teacher(loop)  # type: ignore[attr-defined]
    bench.seed_people(loop)  # type: ignore[attr-defined]
    bench.seed_catalog(loop)  # type: ignore[attr-defined]
    for number in range(1, 31):
        for kind in (1, 2, 3):
            paper_id = f"p-s{number:02d}-{kind}"
            bench._write_paper(  # type: ignore[attr-defined]
                loop,
                bench._paper(paper_id, number, kind, bench.SUBJECT),  # type: ignore[attr-defined]
                kind,
                number - 1,
                bench.intake_pages(kind),  # type: ignore[attr-defined]
            )
    for number in range(31, 36):
        paper_id = f"p-s{number:02d}-x"
        bench._write_paper(  # type: ignore[attr-defined]
            loop,
            bench._paper(paper_id, number, 1, bench.SUBJECT),  # type: ignore[attr-defined]
            1,
            number - 1,
            2,
        )
    for number in range(1, 6):
        paper_id = f"p-s{number:02d}-z"
        bench._write_paper(  # type: ignore[attr-defined]
            loop,
            bench._paper(paper_id, number, 1, bench.OTHER_SUBJECT),  # type: ignore[attr-defined]
            1,
            number - 1,
            2,
        )


def _memory_app() -> object:
    env = {
        "K12_PG_DSN": "",
        "K12_ENV": "development",
        "K12_LOG_FILE": "0",
        "K12_AI_PROVIDER": "mock",
        "K12_RATE_LIMIT_LOGIN": "0",
    }
    with mock.patch.dict(os.environ, env, clear=False):
        return create_app(seed=False, persist=False)


def _class(app: object, **kwargs: object) -> dict[str, object]:
    loop = app.state.loop  # type: ignore[attr-defined]
    with loop.opener() as db:
        result = read_class_analytics(
            ACTOR,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,
            grants=db.grants,
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
            intake=loop.intake,
            **kwargs,  # type: ignore[arg-type]
        )
    if not isinstance(result, Ok):
        raise AssertionError(getattr(result, "code", "class analytics failed"))
    body = result.value
    if not isinstance(body, dict):
        raise AssertionError("class analytics did not return an object")
    return body


def _history(app: object, student_id: str) -> Ok[dict[str, object]] | Err:
    loop = app.state.loop  # type: ignore[attr-defined]
    with loop.opener() as db:
        return read_student_history(
            ACTOR,
            student_id,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,
            grants=db.grants,
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
        )


def _install(pool: object) -> _Counter:
    counter = _Counter()
    original = pool.connection  # type: ignore[attr-defined]

    def connection(*args: object, **kwargs: object) -> _PoolCM:
        return _PoolCM(original(*args, **kwargs), counter)

    pool.connection = connection  # type: ignore[attr-defined]
    return counter


def _database_name(dsn: str) -> str:
    return urlsplit(dsn).path.strip("/").split("/")[-1]


class M03AMemoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _memory_app()
        _seed(cls.app.state.loop)  # type: ignore[attr-defined]

    def test_class_totals_transfer_and_same_title_lessons(self) -> None:
        body = _class(self.app)
        summary = body["summary"]
        self.assertEqual(summary["student_total"], 30)
        self.assertEqual(summary["expected_items"], 810)
        self.assertEqual(summary["confirmed_items"], 660)
        self.assertEqual(summary["expected_pages"], 810)
        self.assertEqual(summary["received_pages"], 600)
        self.assertEqual(summary["complete_paper_count"], 30)
        self.assertEqual(summary["class_avg_correct_rate"], 25.1)
        self.assertEqual(summary["overall_correct_rate"], 25.2)
        titles = [row["lesson_title"] for row in body["lessons"]]
        self.assertEqual(titles.count("方程"), 2)
        self.assertEqual(titles.count("有理数"), 1)
        paired = [row for row in body["lessons"] if row["lesson_title"] == "方程"]
        self.assertTrue(all(row["source_label"] for row in paired))
        plain = [row for row in body["lessons"] if row["lesson_title"] == "有理数"]
        self.assertEqual(plain[0]["source_label"], "")

        snapshot = _class(self.app, group="g7|m3a", view="snapshot")["summary"]
        current = _class(self.app, group="g7|m3b", view="current")["summary"]
        self.assertEqual(snapshot["student_total"], 17)
        self.assertEqual(snapshot["expected_items"], 459)
        self.assertEqual(snapshot["confirmed_items"], 374)
        self.assertEqual(current["student_total"], 15)
        self.assertEqual(current["expected_items"], 351)
        self.assertEqual(current["confirmed_items"], 286)
        self.assertEqual(current["unparticipated_students"], 2)

    def test_revoked_student_and_history_counts(self) -> None:
        allowed = _history(self.app, "s01")
        self.assertIsInstance(allowed, Ok)
        assert isinstance(allowed, Ok)
        self.assertEqual(allowed.value["summary"]["confirmed_items"], 22)
        denied = _history(self.app, "s31")
        self.assertIsInstance(denied, Err)
        assert isinstance(denied, Err)
        self.assertEqual(denied.code, "permission_denied")

    def test_paper_summary_paging_filters_and_hides_unauthorized(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client)
            full = client.get("/api/practice/papers", headers=_csrf(token))
            self.assertEqual(full.status_code, 200, full.text)
            body = full.json()
            self.assertEqual(body["count"], 90)
            self.assertEqual(body["total"], 90)
            self.assertIsNone(body["limit"])
            self.assertFalse(body["has_more"])
            self.assertEqual(body["nav_badges"]["grading_ready_papers"], 60)
            self.assertEqual(body["nav_badges"]["intake_missing_papers"], 60)
            self.assertEqual(body["nav_badges"]["recheck_papers"], 30)
            ids = [row["paper_id"] for row in body["papers"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertNotIn("p-s31-x", ids)
            self.assertNotIn("p-s01-z", ids)
            by_id = {row["paper_id"]: row for row in body["papers"]}
            kind1 = by_id["p-s01-1"]
            self.assertEqual(kind1["page_count"], 9)
            self.assertEqual(kind1["received_pages"], 9)
            self.assertEqual(kind1["missing_pages"], 0)
            self.assertEqual(kind1["missing_page_nos"], [])
            self.assertEqual(kind1["latest_uploaded_at"], "2026-12-13T08:00:00+00:00")
            self.assertTrue(kind1["has_received"])
            self.assertEqual(kind1["confirmed_items"], 9)
            self.assertEqual(kind1["total_items"], 9)
            self.assertEqual(kind1["recheck_count"], 0)
            kind3 = by_id["p-s30-3"]
            self.assertEqual(kind3["received_pages"], 7)
            self.assertEqual(kind3["missing_pages"], 2)
            self.assertEqual(kind3["missing_page_nos"], [8, 9])
            self.assertEqual(kind3["latest_uploaded_at"], "2026-12-13T08:00:00+00:00")
            self.assertEqual(kind3["confirmed_items"], 7)
            self.assertEqual(kind3["recheck_count"], 1)
            self.assertEqual(ids[:2], ["p-s30-3", "p-s29-3"])

            seen: list[str] = []
            offset = 0
            while True:
                page = client.get(
                    "/api/practice/papers",
                    params={"limit": 20, "offset": offset},
                    headers=_csrf(token),
                )
                self.assertEqual(page.status_code, 200, page.text)
                payload = page.json()
                self.assertEqual(payload["total"], 90)
                self.assertEqual(payload["limit"], 20)
                self.assertEqual(payload["offset"], offset)
                self.assertEqual(payload["nav_badges"]["recheck_papers"], 30)
                page_ids = [row["paper_id"] for row in payload["papers"]]
                self.assertEqual(len(page_ids), len(set(page_ids)))
                self.assertEqual(set(page_ids).intersection(seen), set())
                seen.extend(page_ids)
                if not payload["has_more"]:
                    self.assertLessEqual(len(page_ids), 20)
                    break
                self.assertEqual(len(page_ids), 20)
                offset += 20
            self.assertEqual(seen, ids)

            missing = client.get("/api/practice/papers", params={"intake_filter": "missing"})
            received = client.get("/api/practice/papers", params={"intake_filter": "received"})
            recheck = client.get("/api/practice/papers", params={"intake_filter": "recheck"})
            to_grade = client.get("/api/practice/papers", params={"intake_filter": "to_grade", "limit": 5})
            self.assertEqual(to_grade.json()["total"], 60)
            self.assertTrue(all(row["confirmed_items"] < row["total_items"] for row in to_grade.json()["papers"]))
            self.assertEqual(missing.json()["total"], 60)
            self.assertEqual(received.json()["total"], 30)
            self.assertEqual(recheck.json()["total"], 30)
            self.assertTrue(all(row["missing_pages"] > 0 for row in missing.json()["papers"]))
            self.assertTrue(all(row["recheck_count"] > 0 for row in recheck.json()["papers"]))
            refused = client.get("/api/practice/papers", params={"limit": 0})
            self.assertEqual(refused.status_code, 400, refused.text)
            self.assertEqual(refused.json()["code"], "validation_failed")


class M03AIntakeGapTest(unittest.TestCase):
    def test_list_returns_missing_page_numbers_from_the_batch_read(self) -> None:
        from datetime import datetime, timezone

        from backend.identity.domain.records import Grant
        from backend.practice.domain.intake_page import IntakePage
        from backend.practice.domain.item import PracticeItem
        from backend.practice.domain.paper import Paper

        app = _memory_app()
        loop = app.state.loop  # type: ignore[attr-defined]
        _bench().seed_teacher(loop)  # type: ignore[attr-defined]
        when = datetime(2026, 12, 14, tzinfo=timezone.utc)
        with loop.opener() as db:
            db.grants.insert(
                Grant(
                    grant_id="g-gap",
                    teacher_id="teacher-m03a",
                    student_id="s01",
                    subject_id="math",
                    granted_by="teacher-m03a",
                    granted_at=when,
                )
            )
        early = "2026-12-14T01:00:00+00:00"
        later = "2026-12-14T03:00:00+00:00"
        photos = {
            "p-page-1": ((1, early),),
            "p-page-2": ((2, later),),
            "p-none": (),
            "p-both": ((1, early), (2, later)),
        }
        writer = getattr(loop, "composed", None)
        if not hasattr(writer, "place_composed"):
            writer = loop.items
        for paper_id, rows in photos.items():
            paper = Paper(
                paper_id=paper_id,
                teacher_id="teacher-m03a",
                student_id="s01",
                subject_id="math",
                question_version_id="q1",
                answer_version_id="a1",
                asset_ids=(),
                layout_template_id="tpl-m03a",
                review_version_id="rv-m03a",
                file_id=None,
                status="已发放",
                slots_per_page=1,
                layout_kind="slots",
                issued_on="2026-12-14",
                paper_title="gap",
            )
            items = tuple(
                PracticeItem(
                    paper_id=paper_id,
                    order_no=page,
                    question_version_id="q1",
                    answer_version_id="a1",
                    page_no=page,
                )
                for page in (1, 2)
            )
            writer.place_composed(paper, items)
            for page, stamp in rows:
                loop.intake.place(
                    IntakePage(
                        intake_id=paper_id + "-p" + str(page),
                        paper_id=paper_id,
                        page_no=page,
                        file_id=paper_id + "-f" + str(page),
                        checksum=paper_id + "-c" + str(page),
                        uploaded_by="teacher-m03a",
                        uploaded_at=stamp,
                        located_by="manual",
                    ),
                    replace=False,
                )
        reads: list[str] = []
        intake = loop.intake
        batch = intake.currents_of_many
        single = intake.currents

        def currents_of_many(paper_ids: object) -> object:
            reads.append("batch")
            return batch(paper_ids)

        def currents(paper_id: str) -> object:
            reads.append("one")
            return single(paper_id)

        intake.currents_of_many = currents_of_many  # type: ignore[method-assign]
        intake.currents = currents  # type: ignore[method-assign]
        with TestClient(app) as client:
            token = _login(client)
            response = client.get("/api/practice/papers", headers=_csrf(token))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(reads, ["batch"])
        by_id = {row["paper_id"]: row for row in response.json()["papers"]}
        self.assertEqual(by_id["p-page-1"]["missing_page_nos"], [2])
        self.assertEqual(by_id["p-page-1"]["missing_pages"], 1)
        self.assertEqual(by_id["p-page-1"]["latest_uploaded_at"], early)
        self.assertEqual(by_id["p-page-2"]["missing_page_nos"], [1])
        self.assertEqual(by_id["p-page-2"]["missing_pages"], 1)
        self.assertEqual(by_id["p-page-2"]["latest_uploaded_at"], later)
        self.assertEqual(by_id["p-none"]["missing_page_nos"], [1, 2])
        self.assertEqual(by_id["p-none"]["missing_pages"], 2)
        self.assertEqual(by_id["p-none"]["latest_uploaded_at"], "")
        self.assertEqual(by_id["p-both"]["missing_page_nos"], [])
        self.assertEqual(by_id["p-both"]["missing_pages"], 0)
        self.assertEqual(by_id["p-both"]["latest_uploaded_at"], later)


class M03APgTest(unittest.TestCase):
    def test_class_sql_execute_count_stays_batched(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = _database_name(dsn)
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        if name == "k12_trial":
            self.fail("refusing the trial database")
        lock = _recreate_lock(dsn)
        env = {
            "K12_PG_DSN": lock,
            "K12_ENV": "development",
            "K12_LOG_FILE": "0",
            "K12_AI_PROVIDER": "mock",
            "K12_RATE_LIMIT_LOGIN": "0",
        }
        app = None
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                app = create_app(seed=False, persist=True)
            _seed(app.state.loop)  # type: ignore[attr-defined]
            counter = _install(app.state.loop.identity)  # type: ignore[attr-defined]
            counter.enabled = True
            started = time.perf_counter()
            body = _class(app)
            elapsed = time.perf_counter() - started
            counter.enabled = False
            self.assertGreater(counter.n, 0)
            self.assertLessEqual(counter.n, SQL_CAP, f"sql={counter.n} wall={elapsed:.3f}s")
            self.assertEqual(body["summary"]["student_total"], 30)
            self.assertEqual(body["summary"]["confirmed_items"], 660)
            self.assertEqual(body["summary"]["expected_items"], 810)
            counter.reset()
            counter.enabled = True
            history = _history(app, "s01")
            counter.enabled = False
            self.assertIsInstance(history, Ok)
            assert isinstance(history, Ok)
            self.assertEqual(history.value["summary"]["confirmed_items"], 22)
            self.assertLessEqual(counter.n, 30, f"history sql={counter.n}")
            counter.reset()
            counter.enabled = True
            denied = _history(app, "s31")
            counter.enabled = False
            self.assertIsInstance(denied, Err)
            assert isinstance(denied, Err)
            self.assertEqual(denied.code, "permission_denied")
            self.assertLessEqual(counter.n, 10, f"revoked sql={counter.n}")
        finally:
            if app is not None:
                close = getattr(app.state.loop.identity, "close", None)  # type: ignore[attr-defined]
                if close is not None:
                    close()
            _drop_lock(dsn)


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": "teacher-m03a", "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _admin_dsn(dsn: str) -> str:
    parts = urlsplit(dsn)
    return urlunsplit((parts.scheme, parts.netloc, "/postgres", "", ""))


def _recreate_lock(dsn: str) -> str:
    import psycopg

    admin = _admin_dsn(dsn)
    with psycopg.connect(admin, autocommit=True, connect_timeout=5) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {LOCK_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {LOCK_DB}")
    parts = urlsplit(dsn)
    return urlunsplit((parts.scheme, parts.netloc, "/" + LOCK_DB, "", ""))


def _drop_lock(dsn: str) -> None:
    import psycopg

    admin = _admin_dsn(dsn)
    with psycopg.connect(admin, autocommit=True, connect_timeout=5) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {LOCK_DB} WITH (FORCE)")
