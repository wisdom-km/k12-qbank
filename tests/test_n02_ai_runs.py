"""N02: a recognition run never stays open for good, and the daily limit holds when clicks arrive together."""

from __future__ import annotations

import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from backend.ai.adapters.memory_runs import MemoryRuns
from backend.ai.adapters.slot_vision import SlotVision
from backend.ai.application import recognize
from backend.ai.domain.day import school_day
from backend.ai.domain.records import Run
from backend.bootstrap.stdout_log import StdoutLogger
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID
from backend.kernel.result import StoreFault
from tests.test_m05a_mistake_center import _csrf, _issue_body, _login, _pg_app, _upload, _world


def _run(intake_id: str, started: datetime) -> Run:
    return Run(
        run_id="run-" + uuid.uuid4().hex,
        intake_id=intake_id,
        provider="mock",
        model="mock",
        prompt_version="v",
        status="queued",
        started_at=started.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def _finish(runs: object, run_id: str, status: str = "succeeded") -> None:
    runs.finish(  # type: ignore[attr-defined]
        run_id, status=status, error_code="", input_tokens=0, output_tokens=0, external_match="", page_match="", suggestions=()
    )


class RunRulesTest(unittest.TestCase):
    def test_silent_run_is_given_up_and_its_late_answer_is_ignored(self) -> None:
        runs = MemoryRuns()
        now = datetime.now(timezone.utc)
        silent = _run("in-1", now - timedelta(minutes=31))
        runs.insert(silent)
        fresh = _run("in-1", now)
        runs.insert(fresh)
        self.assertEqual((runs.get(silent.run_id).status, runs.get(silent.run_id).error_code), ("failed", "interrupted"))
        _finish(runs, silent.run_id)
        self.assertEqual(runs.get(silent.run_id).status, "failed")
        with self.assertRaises(StoreFault) as busy:
            runs.insert(_run("in-1", now))
        self.assertEqual(busy.exception.code, "ai_run_in_progress")

    def test_answer_is_saved_when_the_first_write_fails(self) -> None:
        runs = mock.Mock()
        runs.finish.side_effect = [RuntimeError("synthetic"), None]
        with mock.patch.object(recognize, "_RETRY_PAUSES", (0, 0)):
            saved = recognize._finished(lambda: runs.finish("r"), StdoutLogger(), "req", 0.0)
        self.assertTrue(saved)
        self.assertEqual(runs.finish.call_count, 2)

    def test_day_turns_over_at_midnight_in_beijing(self) -> None:
        self.assertEqual(school_day(datetime(2026, 12, 26, 15, 59, tzinfo=timezone.utc)), "2026-12-26")
        self.assertEqual(school_day(datetime(2026, 12, 26, 16, 0, tzinfo=timezone.utc)), "2026-12-27")

    def test_run_names_the_model_of_the_saved_slot(self) -> None:
        slot = SimpleNamespace(source="db", provider="openai_compatible", model_name="vision-x")
        with mock.patch("backend.ai.adapters.slot_vision.resolve", return_value=slot):
            stores = SimpleNamespace(model=SlotVision(None, None, None))
            self.assertEqual(recognize._channel(stores), ("openai_compatible", "vision-x"))


class RunRulesPgTest(unittest.TestCase):
    def test_limit_holds_when_two_clicks_arrive_together(self) -> None:
        if not os.environ.get("K12_PG_DSN", "").strip():
            self.skipTest("K12_PG_DSN is not set")
        app = _pg_app()
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            world = _world(app, client, token)
            intakes = []
            for _ in range(2):
                issued = client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token))
                paper_id = str(issued.json()["paper_id"])
                _upload(client, token, paper_id)
                intakes.append(app.state.loop.intake.current(paper_id, 1).intake_id)  # type: ignore[attr-defined]
        runs = app.state.loop.ai_runs  # type: ignore[attr-defined]
        now = datetime.now(timezone.utc)
        day = school_day(now)
        used = runs.count_started_on(day)

        def start(intake_id: str) -> str:
            try:
                runs.insert(_run(intake_id, now), day=day, limit=used + 1)
                return "ok"
            except StoreFault as fault:
                return fault.code

        with ThreadPoolExecutor(2) as jobs:
            self.assertEqual(sorted(jobs.map(start, intakes)), ["ai_daily_limit", "ok"])


if __name__ == "__main__":
    unittest.main()
