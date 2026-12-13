"""Safety checks for the trial-pack drill. The live round trip is not a unit test."""

from __future__ import annotations

import io
import os
import re
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from backend.practice.domain.intake_image import image_kind, strip_jpeg_capture
from scripts.drill_trial_pack import (
    DrillContainerError,
    DrillFail,
    _container,
    guard,
    main,
    match_host_port,
    minimal_jpeg,
    refused_name,
    requested_container,
    select_container,
)
from scripts.drill_trial_v2 import v2_fingerprint

_ROOT = Path(__file__).resolve().parents[1]
_PLANTED = "drill-placeholder-value"
_DSN = "postgresql://k12:" + _PLANTED + "@127.0.0.1:5432/"
_DOCS = (
    _ROOT / "docs" / "ops" / "trial-handoff-checklist.md",
    _ROOT / "docs" / "ops" / "trial-recording-script.md",
)
_LEAK = re.compile(
    r"://[^/\s:]+:[^/\s@]+@|\bsk-[A-Za-z0-9]{8,}|\bAKIA[0-9A-Z]{16}|BEGIN (?:RSA |OPENSSH )?PRIVATE KEY|api_key\s*[:=]\s*\S+",
    re.IGNORECASE,
)


class DrillGuardTest(unittest.TestCase):
    def test_refused_names(self) -> None:
        self.assertTrue(refused_name("k12"))
        self.assertTrue(refused_name("K12"))
        self.assertTrue(refused_name("k12_trial"))
        self.assertTrue(refused_name("K12_TRIAL"))
        self.assertTrue(refused_name("postgres"))
        self.assertTrue(refused_name("k12_r11_src"))
        self.assertTrue(refused_name("k12_r11_dst"))
        self.assertFalse(refused_name("k12_trial_extra"))
        self.assertFalse(refused_name("k12_d5_schema"))

    def test_empty_dsn_exits_2(self) -> None:
        code, out, err = _run([], {"K12_PG_DSN": ""})
        self.assertEqual(code, 2)
        self.assertIn("K12_PG_DSN is empty", err)
        self.assertNotIn(_PLANTED, out + err)

    def test_live_database_names_exit_2(self) -> None:
        for name in ("k12", "k12_trial", "K12_TRIAL", "postgres", "k12_r11_src", "k12_r11_dst"):
            with self.subTest(name=name):
                code, out, err = _run([], {"K12_PG_DSN": _DSN + name})
                self.assertEqual(code, guard(_DSN + name, None))
                self.assertEqual(code, 2)
                self.assertIn("refusing database " + name, err)
                self.assertNotIn(_PLANTED, out + err)

    def test_v2_fingerprint_refuses_live_databases_before_connect(self) -> None:
        for name in ("k12", "k12_trial", "postgres", "k12_d5_schema"):
            with self.subTest(name=name):
                with self.assertRaises(DrillFail) as caught:
                    v2_fingerprint(_DSN + name)
                self.assertEqual(caught.exception.code, "fingerprint_target")

    def test_port_8765_exits_2_without_leaking_the_password(self) -> None:
        code, out, err = _run(["--port", "8765"], {"K12_PG_DSN": _DSN + "k12_d5_schema"})
        self.assertEqual(code, 2)
        self.assertIn("8765", err)
        self.assertNotIn(_PLANTED, out + err)
        self.assertNotIn("k12_d5_schema", err)


class DrillJpegTest(unittest.TestCase):
    def test_minimal_jpeg_is_accepted_by_the_intake_checker(self) -> None:
        body = minimal_jpeg()
        self.assertTrue(body.startswith(b"\xff\xd8"))
        self.assertTrue(body.endswith(b"\xff\xd9"))
        self.assertEqual(image_kind(body), "jpeg")
        stripped = strip_jpeg_capture(body)
        self.assertEqual(image_kind(stripped), "jpeg")
        self.assertTrue(stripped.startswith(b"\xff\xd8"))
        self.assertTrue(stripped.endswith(b"\xff\xd9"))


class DrillHandoffDocTest(unittest.TestCase):
    def test_handoff_docs_exist_and_carry_no_real_book_or_secret(self) -> None:
        for path in _DOCS:
            text = path.read_text(encoding="utf-8")
            self.assertGreater(len(text), 200)
            self.assertNotIn("课课练", text)
            self.assertIsNone(_LEAK.search(text), path.name)


class TrialPackContainerTest(unittest.TestCase):
    def test_k12_trial_is_refused_when_the_name_matches_exactly(self) -> None:
        code, out, err = _run([], {"K12_PG_DSN": _DSN + "k12_trial"})
        self.assertEqual(code, 2)
        self.assertIn("refusing database k12_trial", err)
        self.assertNotIn(_PLANTED, out + err)

    def test_trial_container_is_refused_when_the_name_contains_the_marker(self) -> None:
        with mock.patch("scripts.drill_trial_pack.subprocess.run") as run:
            code, out, err = _run(
                ["--container", "k12-trial-postgres-1"],
                {"K12_PG_DSN": _DSN + "k12_d5_schema"},
            )
        self.assertEqual(code, 2)
        self.assertIn("k12-trial-postgres", err.casefold())
        self.assertNotIn(_PLANTED, out + err)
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
        with mock.patch("scripts.drill_trial_pack.subprocess.run", return_value=completed) as run:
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
            with mock.patch("scripts.drill_trial_pack.subprocess.run") as run:
                self.assertEqual(_container("55432", requested_container("from-flag")), "from-flag")
                self.assertEqual(_container("55432", requested_container(None)), "from-env")
            run.assert_not_called()

    def test_docker_ps_failure_is_refused_when_the_command_exits_nonzero(self) -> None:
        completed = subprocess.CompletedProcess(args=["docker"], returncode=1, stdout="", stderr="hidden")
        with mock.patch("scripts.drill_trial_pack.subprocess.run", return_value=completed):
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


def _run(argv: list[str], env: dict[str, str]) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with mock.patch.dict(os.environ, env, clear=False):
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()
