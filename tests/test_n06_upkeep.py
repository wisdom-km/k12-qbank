"""OPS-04: the admin learns about an old backup or a full disk before it hurts."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from collections import namedtuple
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap import routes_upkeep
from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from scripts import backup_trial, upgrade_trial
from tests.test_n03_student_account_batch import _ENV
from tests.test_n04_upgrade_trial import FakeStack, _fake_opened

NOW = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)
GB = 1024**3
Usage = namedtuple("Usage", "total used free")


def _view(days: int | None, measured: int | None = 500 * GB, here: int | None = 900 * GB, matters: bool = True):
    note = None if days is None else (NOW - timedelta(days=days), measured)
    return routes_upkeep.upkeep_view(note, here, NOW, matters)


class ReminderTest(unittest.TestCase):
    def test_a_backup_is_due_after_seven_days(self) -> None:
        self.assertFalse(_view(6)["remind_backup"])
        self.assertTrue(_view(7)["remind_backup"])
        self.assertTrue(_view(None)["remind_backup"])

    def test_nothing_to_lose_means_no_reminder(self) -> None:
        self.assertFalse(_view(None, matters=False)["remind_backup"])

    def test_a_clock_set_back_does_not_give_negative_days(self) -> None:
        self.assertEqual(_view(-2)["days_since_backup"], 0)

    def test_the_smaller_disk_counts(self) -> None:
        self.assertFalse(_view(1)["low_space"])
        full = _view(1, measured=3 * GB)
        self.assertTrue(full["low_space"])
        self.assertEqual(full["low_free_bytes"], 3 * GB)
        self.assertTrue(_view(1, here=2 * GB)["low_space"])
        self.assertFalse(_view(None, here=None)["low_space"])

    def test_a_broken_note_reads_as_no_backup(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            place = Path(raw)
            self.assertIsNone(routes_upkeep.read_note(place))
            for text in ("", "[]", "{}", '{"finished_at": "soon"}', '{"finished_at": "2026-12-27T03:00:00"}'):
                (place / routes_upkeep.NOTE_NAME).write_text(text, encoding="utf-8")
                self.assertIsNone(routes_upkeep.read_note(place), text)


class NoteTest(unittest.TestCase):
    def test_the_app_reads_what_the_backup_wrote(self) -> None:
        with tempfile.TemporaryDirectory() as raw, mock.patch.dict(os.environ, {"K12_LOG_DIR": raw}):
            self.assertTrue(backup_trial.note_backup(Path(raw), "", ""))
            self.assertEqual(backup_trial.NOTE_NAME, routes_upkeep.NOTE_NAME)
            found = routes_upkeep.read_note(Path(raw))
            assert found is not None
            self.assertLess(abs((datetime.now(timezone.utc) - found[0]).total_seconds()), 60)
            self.assertGreater(found[1] or 0, 0)
            row = json.loads((Path(raw) / backup_trial.NOTE_NAME).read_text(encoding="utf-8"))
            self.assertEqual(set(row), {"schema_version", "finished_at", "free_bytes"})

    def test_a_note_that_cannot_be_copied_does_not_raise(self) -> None:
        failed = mock.Mock(returncode=1)
        with (
            tempfile.TemporaryDirectory() as raw,
            mock.patch.object(backup_trial, "run", return_value=failed),
            mock.patch.object(backup_trial, "which", return_value="docker"),
            redirect_stderr(io.StringIO()),
        ):
            self.assertFalse(backup_trial.note_backup(Path(raw), "compose.yml", ""))

    def test_only_a_checked_backup_is_noted(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            out = Path(raw)

            def back_up(argv: list[str]) -> int:
                self.assertIn("--no-note", argv)
                (out / "synth.tar.gz.enc").write_bytes(b"synthetic")
                return 0

            def broken(_archive: Path) -> object:
                raise RuntimeError("synthetic")

            make = upgrade_trial.backup_maker("compose.yml", "", out)
            with mock.patch.object(backup_trial, "main", back_up), mock.patch.object(backup_trial, "note_backup") as noted:
                with mock.patch.object(upgrade_trial, "opened", broken), self.assertRaises(upgrade_trial.UpgradeError):
                    make()
                noted.assert_not_called()
                (out / "synth.tar.gz.enc").unlink()
                with mock.patch.object(upgrade_trial, "opened", _fake_opened):
                    make()
                noted.assert_called_once()

    def test_backup_only_never_stops_the_site(self) -> None:
        stack = FakeStack()
        with redirect_stdout(io.StringIO()):
            code = upgrade_trial.back_up_only(stack, lambda: Path("synth.tar.gz.enc"))  # type: ignore[arg-type]
        self.assertEqual((code, stack.steps), (upgrade_trial.DONE, ["preflight"]))


class RouteTest(unittest.TestCase):
    def test_only_an_admin_may_read_it(self) -> None:
        with mock.patch.dict(os.environ, {**_ENV, "K12_PG_DSN": ""}), TestClient(create_app(seed=True)) as client:
            self.assertEqual(client.get("/api/admin/upkeep").status_code, 401)
            client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
            self.assertEqual(client.get("/api/admin/upkeep").status_code, 403)
            client.post("/api/login", json={"username": "admin-synth", "secret": SYNTH_SECRET})
            with mock.patch.object(routes_upkeep.shutil, "disk_usage", return_value=Usage(1, 1, 900 * GB)):
                seen = client.get("/api/admin/upkeep")
            self.assertEqual(seen.status_code, 200, seen.text)
            self.assertFalse(seen.json()["remind_backup"], "a process without a database keeps nothing")


@unittest.skipUnless(os.environ.get("K12_PG_DSN"), "needs PostgreSQL")
class PostgresRouteTest(unittest.TestCase):
    def test_the_reminder_starts_with_the_first_paper_and_stops_after_a_backup(self) -> None:
        from tests.test_n03_student_account_batch import StudentAccountBatchPgTest

        app = StudentAccountBatchPgTest._app(self)  # type: ignore[arg-type]
        with (
            tempfile.TemporaryDirectory() as raw,
            mock.patch.dict(os.environ, {"K12_LOG_DIR": raw}),
            TestClient(app) as client,
        ):
            client.post("/api/login", json={"username": "admin-synth", "secret": SYNTH_SECRET})
            for papers, wanted in ((False, False), (True, True)):
                with mock.patch.object(app.state.loop.practice, "has_papers", return_value=papers):
                    self.assertIs(client.get("/api/admin/upkeep").json()["remind_backup"], wanted)
            backup_trial.note_backup(Path(raw), "", "")
            with mock.patch.object(app.state.loop.practice, "has_papers", return_value=True):
                self.assertFalse(client.get("/api/admin/upkeep").json()["remind_backup"])


if __name__ == "__main__":
    unittest.main()
