"""Joint restore drill. The live database name is always refused.

The round trip runs only when K12_PG_DSN names a scratch database.
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from scripts.drill_joint_restore import (
    DrillContainerError,
    _container,
    database_name,
    main,
    match_host_port,
    refused,
    requested_container,
    select_container,
)

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "drill_joint_restore.py"


class JointRestoreGuardTest(unittest.TestCase):
    def test_the_live_database_name_is_refused(self) -> None:
        self.assertTrue(refused("k12"))
        self.assertTrue(refused("K12"))
        self.assertTrue(refused("k12_trial"))
        self.assertTrue(refused("K12_TRIAL"))
        self.assertTrue(refused("postgres"))
        self.assertTrue(refused("Postgres"))
        self.assertTrue(refused("k12_m11_src"))
        self.assertTrue(refused("k12_m11_dst"))
        self.assertFalse(refused("k12_trial_extra"))
        self.assertFalse(refused("k12_d5_schema"))
        self.assertEqual(database_name("postgresql://role@127.0.0.1:5432/k12_d5_schema"), "k12_d5_schema")


class JointRestoreDrillTest(unittest.TestCase):
    def test_scratch_database_and_two_files_restore_together(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        if refused(database_name(dsn)):
            self.fail(f"refusing database {database_name(dsn)}")
        env = os.environ.copy()
        env["K12_PG_DSN"] = dsn
        completed = subprocess.run(
            [sys.executable, str(_SCRIPT)],
            cwd=_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        secret = urlsplit(dsn).password or ""
        if secret:
            self.assertNotIn(secret, completed.stdout)
            self.assertNotIn(secret, completed.stderr)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("DRILL PASS:", completed.stdout)
        self.assertIn("database=k12_m11_dst", completed.stdout)
        self.assertIn("files=2", completed.stdout)
        self.assertNotIn("database=k12 ", completed.stdout)


class JointRestoreContainerTest(unittest.TestCase):
    def test_k12_trial_is_refused_when_the_name_matches_exactly(self) -> None:
        dsn = "postgresql://k12:placeholder@127.0.0.1:1/k12_trial"
        with mock.patch.dict(os.environ, {"K12_PG_DSN": dsn}, clear=False):
            with mock.patch("scripts.drill_joint_restore.subprocess.run") as run:
                code = main([])
        self.assertEqual(code, 2)
        run.assert_not_called()

    def test_trial_container_is_refused_when_the_name_contains_the_marker(self) -> None:
        dsn = "postgresql://k12:placeholder@127.0.0.1:1/k12_d5_schema"
        with mock.patch.dict(os.environ, {"K12_PG_DSN": dsn}, clear=False):
            with mock.patch("scripts.drill_joint_restore.subprocess.run") as run:
                code = main(["--container", "k12-trial-postgres-1"])
        self.assertEqual(code, 2)
        run.assert_not_called()
        for name in ("K12-Trial-Postgres-1", "prefix-k12-trial-postgres-extra"):
            with self.assertRaises(DrillContainerError) as caught:
                _container("55432", name)
            self.assertIn("k12-trial-postgres", str(caught.exception).casefold())

    def test_one_container_is_selected_when_host_port_55432_maps_to_5432(self) -> None:
        for ports in (
            "0.0.0.0:55432->5432/tcp",
            "127.0.0.1:55432->5432/tcp",
            "[::]:55432->5432/tcp",
            "0.0.0.0:55432->5432/tcp, [::]:55432->5432/tcp",
        ):
            listing = f"cid\tscratch\t{ports}\n"
            self.assertEqual(select_container(listing, "55432", ""), "cid", ports)
        self.assertFalse(match_host_port("0.0.0.0:55432->5433/tcp", "55432"))
        self.assertFalse(match_host_port("0.0.0.0:155432->5432/tcp", "55432"))
        self.assertFalse(match_host_port("0.0.0.0:55433->5432/tcp", "55432"))
        listing = "\n".join(
            (
                "trialid\tk12-trial-postgres-1\t0.0.0.0:5432->5432/tcp",
                "scratch\tk12-m00b-pg\t127.0.0.1:55432->5432/tcp, [::]:55432->5432/tcp",
                "other\tother-pg\t0.0.0.0:55433->5432/tcp",
            )
        )
        completed = subprocess.CompletedProcess(
            args=["docker"], returncode=0, stdout=listing, stderr="hidden"
        )
        with mock.patch("scripts.drill_joint_restore.subprocess.run", return_value=completed) as run:
            found = _container("55432", "")
        self.assertEqual(found, "scratch")
        called = run.call_args.args[0]
        self.assertEqual(called[:3], ["docker", "ps", "--format"])
        self.assertNotIn("--filter", called)
        self.assertIn("{{.Ports}}", called[3])

    def test_selection_is_refused_when_zero_containers_match(self) -> None:
        listing = "\n".join(
            (
                "trialid\tk12-trial-postgres-1\t127.0.0.1:55432->5432/tcp",
                "other\tother-pg\t127.0.0.1:5432->5432/tcp",
            )
        )
        with self.assertRaises(DrillContainerError) as caught:
            select_container(listing, "55432", "")
        self._assert_hint(str(caught.exception), "0")

    def test_selection_is_refused_when_many_containers_match(self) -> None:
        listing = "\n".join(
            (
                "aaa\tscratch-a\t127.0.0.1:55432->5432/tcp",
                "bbb\tscratch-b\t0.0.0.0:55432->5432/tcp",
            )
        )
        with self.assertRaises(DrillContainerError) as caught:
            select_container(listing, "55432", "")
        self._assert_hint(str(caught.exception), "2")

    def test_explicit_container_is_used_when_the_flag_or_environment_names_it(self) -> None:
        with mock.patch.dict(os.environ, {"K12_DRILL_PG_CONTAINER": "from-env"}, clear=False):
            self.assertEqual(requested_container("from-flag"), "from-flag")
            self.assertEqual(requested_container(None), "from-env")
            self.assertEqual(requested_container(""), "from-env")
            with mock.patch("scripts.drill_joint_restore.subprocess.run") as run:
                self.assertEqual(_container("55432", requested_container("from-flag")), "from-flag")
                self.assertEqual(_container("55432", requested_container(None)), "from-env")
            run.assert_not_called()

    def test_docker_ps_failure_is_refused_when_the_command_exits_nonzero(self) -> None:
        completed = subprocess.CompletedProcess(args=["docker"], returncode=1, stdout="", stderr="hidden")
        with mock.patch("scripts.drill_joint_restore.subprocess.run", return_value=completed):
            with self.assertRaises(DrillContainerError) as caught:
                _container("55432", "")
        text = str(caught.exception)
        self.assertIn("docker ps exited 1", text)
        self.assertNotIn("hidden", text)
        self._assert_hint(text, "docker ps exited 1")

    def _assert_hint(self, text: str, detail: str) -> None:
        self.assertIn("no single container publishes this port", text)
        self.assertIn(detail, text)
        self.assertIn("--container", text)
        self.assertIn("K12_DRILL_PG_CONTAINER", text)
        self.assertIn("k12-trial-postgres", text)
        self.assertIn("will not pick the first container", text)
