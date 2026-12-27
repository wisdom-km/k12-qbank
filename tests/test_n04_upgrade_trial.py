"""OPS-03: a failed step never leaves the site down with the data changed."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from scripts import upgrade_trial
from scripts.trial_stack import Stack, UpgradeError

_STAMP = "20261227t000000"
_TAG = "before-" + _STAMP


class FakeStack:
    """Records the order of steps and fails where it is told to."""

    def __init__(self, *failures: str) -> None:
        self.steps: list[str] = []
        self.failures = list(failures)

    def _step(self, name: str) -> None:
        self.steps.append(name)
        if name in self.failures:
            self.failures.remove(name)
            raise UpgradeError(name)

    def current_image(self) -> str:
        self._step("current_image")
        return "sha256:old"

    def tag(self, image: str, tag: str) -> None:
        self._step(f"tag {image} {tag}")

    def use_image(self, tag: str) -> None:
        self._step(f"use_image {tag}")

    def replace_database(self, dump: Path, stamp: str) -> str:
        self._step("replace_database")
        return "k12_synth_old"

    def repair_files(self, source: Path, rows: list[dict[str, object]]) -> int:
        self._step("repair_files")
        return 0

    def save_logs(self, target: Path) -> None:
        self._step("save_logs")

    def __getattr__(self, name: str) -> object:
        return lambda: self._step(name)


class UpgradeOrderTest(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.state = Path(holder.name) / "state"
        self.archive = Path(holder.name) / "synth.tar.gz.enc"
        self.archive.write_bytes(b"synthetic")

    def _run(self, stack: FakeStack, backup_fails: bool = False) -> tuple[int, str]:
        def backup() -> Path:
            stack._step("backup")
            if backup_fails:
                raise UpgradeError("backup")
            return self.archive

        shown = io.StringIO()
        with redirect_stdout(shown), mock.patch.object(upgrade_trial, "opened", _fake_opened):
            code = upgrade_trial.upgrade(stack, backup, self.state, _STAMP)  # type: ignore[arg-type]
        return code, shown.getvalue()

    def _status(self) -> str:
        return str(json.loads((self.state / "last.json").read_text(encoding="utf-8"))["status"])

    def test_the_site_stops_before_the_backup_and_the_new_version_starts_after_it(self) -> None:
        stack = FakeStack()
        code, _ = self._run(stack)
        self.assertEqual(code, upgrade_trial.DONE)
        self.assertEqual(
            stack.steps,
            ["preflight", "current_image", f"tag sha256:old {_TAG}", "build", "stop_site", "backup",
             "start_app", "wait_ready", "start_web", "check_web"],
        )
        self.assertEqual(self._status(), "done")

    def test_a_failed_check_or_build_never_stops_the_site(self) -> None:
        for step in ("preflight", "build"):
            stack = FakeStack(step)
            code, _ = self._run(stack)
            self.assertEqual(code, upgrade_trial.REFUSED)
            self.assertNotIn("stop_site", stack.steps)

    def test_a_failed_backup_starts_the_old_version_without_touching_data(self) -> None:
        stack = FakeStack()
        code, _ = self._run(stack, backup_fails=True)
        self.assertEqual(code, upgrade_trial.ROLLED_BACK)
        self.assertIn("resume_old", stack.steps)
        self.assertNotIn("start_app", stack.steps)
        self.assertNotIn("replace_database", stack.steps)

    def test_a_failure_after_the_backup_restores_data_then_the_old_version(self) -> None:
        for step in ("start_app", "wait_ready", "start_web", "check_web"):
            stack = FakeStack(step)
            code, shown = self._run(stack)
            self.assertEqual(code, upgrade_trial.ROLLED_BACK, step)
            tail = stack.steps[stack.steps.index("save_logs") + 1:]
            self.assertEqual(
                tail,
                ["stop_site", "replace_database", "repair_files", f"use_image {_TAG}", "start_app",
                 "wait_ready", "start_web", "check_web"],
            )
            self.assertIn("k12_synth_old", shown)
            self.assertEqual(self._status(), "rolled_back")

    def test_a_failed_rollback_says_where_the_backup_is(self) -> None:
        code, shown = self._run(FakeStack("wait_ready", "replace_database"))
        self.assertEqual(code, upgrade_trial.NEEDS_PERSON)
        self.assertIn(str(self.archive), shown)
        self.assertIn(_TAG, shown)

    def test_two_upgrades_cannot_run_together(self) -> None:
        with upgrade_trial.only_one(self.state):
            with self.assertRaises(UpgradeError):
                with upgrade_trial.only_one(self.state):
                    self.fail("second run started")
        with upgrade_trial.only_one(self.state):
            pass

    def test_rollback_needs_a_record_and_a_backup_that_exists(self) -> None:
        with self.assertRaises(UpgradeError):
            upgrade_trial._last(self.state)
        self._run(FakeStack())
        self.assertEqual(upgrade_trial._last(self.state)["image"], _TAG)
        self.archive.unlink()
        with self.assertRaises(UpgradeError):
            upgrade_trial._last(self.state)


class StackTest(unittest.TestCase):
    def _stack(self, database: str) -> Stack:
        def fake(argv: list[str], env: dict[str, str], body: bytes | None = None) -> object:
            out = b""
            if "config" in argv:
                out = b'{"name": "k12-synth", "services": {"app": {}}}'
            if "printenv" in argv:
                out = database.encode()
            self.calls.append((argv, body))
            return mock.Mock(returncode=0, stdout=out)

        self.calls: list[tuple[list[str], bytes | None]] = []
        for target, value in (("scripts.trial_stack.which", lambda name: name), ("scripts.trial_stack.run", fake)):
            patch = mock.patch(target, value)
            patch.start()
            self.addCleanup(patch.stop)
        guard = mock.patch.dict("os.environ", {})
        guard.start()
        self.addCleanup(guard.stop)
        return Stack("compose.yml", "")

    def test_the_development_database_is_refused(self) -> None:
        for name in ("k12", "K12", 'x"; DROP DATABASE y'):
            with self.assertRaises(UpgradeError):
                self._stack(name).tag("sha256:old", _TAG)

    def test_a_replaced_database_is_renamed_and_never_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            dump = Path(raw) / "db.sql"
            dump.write_bytes(b"SELECT 1;")
            kept = self._stack("k12_synth").replace_database(dump, _STAMP)
        self.assertEqual(kept, "k12_synth_old_" + _STAMP)
        sent = b"\n".join(body or b"" for _, body in self.calls)
        self.assertNotIn(b"DROP", sent.upper())
        self.assertLess(sent.index(b"SELECT 1;"), sent.index(b'RENAME TO "k12_synth_old_'))

    def test_the_old_image_gets_its_own_tag(self) -> None:
        self._stack("k12_synth").tag("sha256:old", _TAG)
        self.assertEqual(self.calls[-1][0], ["docker", "tag", "sha256:old", "k12-synth-app:" + _TAG])


class _fake_opened:
    def __init__(self, archive: Path) -> None:
        self.archive = archive

    def __enter__(self) -> tuple[Path, dict[str, object]]:
        return self.archive.parent, {"files": []}

    def __exit__(self, *_: object) -> None:
        return None


if __name__ == "__main__":
    unittest.main()
