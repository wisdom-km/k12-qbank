"""The docker commands behind upgrade_trial.py. Compose settings hold secrets and are never printed."""

from __future__ import annotations

import json
import os
import re
import shutil
import ssl
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from scripts.trial_bundle import is_dev_database, run, safe_relative, sha256_file, which

_DB_NAME = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
_READY = "http://127.0.0.1:8765/health/ready"
_APP_USER = "10001:10001"


class UpgradeError(Exception):
    """A step failed. The text is shown to the person at the keyboard."""


class Stack:
    def __init__(self, compose_file: str, env_file: str, ready_seconds: int = 180) -> None:
        self._docker = which("docker")
        self._base = [self._docker, "compose"]
        if env_file:
            self._base += ["--env-file", env_file]
        self._base += ["-f", compose_file]
        self._ready_seconds = ready_seconds
        self._database = ""
        self._image = ""

    def preflight(self) -> None:
        """Refuse unless the running site is healthy. Otherwise there is nothing sound to go back to."""
        if not self._id("postgres") or not self._id("app"):
            raise UpgradeError("网站没有在运行，请先启动它")
        if self._try("exec", "-T", "app", "curl", "-fsS", _READY) is None:
            raise UpgradeError("当前网站或数据库不正常，请先修好再升级")
        self._load()
        used = int(self._sql("postgres", f"SELECT pg_database_size('{self._database}')").strip() or 0)
        listed = self._try("exec", "-T", "app", "du", "-sb", "/data/files")
        used += int((listed or b"0").split()[0])
        if shutil.disk_usage(tempfile.gettempdir()).free < used * 3 + 1024**3:
            raise UpgradeError("磁盘空间不够做备份，请先腾出空间")

    def current_image(self) -> str:
        return self._out([self._docker, "inspect", "--format", "{{.Image}}", self._id("app")], "读不到当前版本")

    def tag(self, image: str, tag: str) -> None:
        self._load()
        self._out([self._docker, "tag", image, f"{self._repository()}:{tag}"], "旧版本没有留好")

    def use_image(self, tag: str) -> None:
        self._load()
        self._out([self._docker, "tag", f"{self._repository()}:{tag}", self._image], "旧版本镜像找不到了")

    def build(self) -> None:
        self._compose("新版本没有构建成功", "build", "app")

    def stop_site(self) -> None:
        self._compose("网站没有停下来", "stop", "nginx", "app")

    def resume_old(self) -> None:
        self._compose("旧版本没有启动", "start", "app")

    def start_app(self) -> None:
        self._compose("程序没有启动", "up", "-d", "--no-build", "--no-deps", "--force-recreate", "app")

    def start_web(self) -> None:
        # The proxy keeps the old address of the app and the old config until it restarts.
        self._compose("网页服务没有启动", "up", "-d", "--no-deps", "nginx")
        self._compose("网页服务没有启动", "restart", "nginx")

    def wait_ready(self) -> None:
        """Ready means the database answers and holds exactly the migrations of this version."""
        deadline = time.monotonic() + self._ready_seconds
        while time.monotonic() < deadline:
            if self._try("exec", "-T", "app", "curl", "-fsS", _READY) is not None:
                return
            state = self._out(
                [self._docker, "inspect", "--format", "{{.RestartCount}} {{.State.Status}}", self._id("app")],
                "读不到程序状态",
            ).split()
            if int(state[0]) >= 2 or state[1] in {"exited", "dead"}:
                raise UpgradeError("程序启动后退出了，多半是数据库迁移没有成功")
            time.sleep(3)
        raise UpgradeError("程序没有在限定时间内就绪")

    def check_web(self) -> None:
        published = self._compose("读不到网站端口", "port", "nginx", "443").decode("utf-8").split()
        port = published[0].rsplit(":", 1)[1] if published else ""
        # The trial certificate is self-signed, and this request stays on this machine.
        trust = ssl.create_default_context()
        trust.check_hostname = False
        trust.verify_mode = ssl.CERT_NONE
        for _ in range(10):
            try:
                with urllib.request.urlopen(f"https://127.0.0.1:{port}/login", timeout=5, context=trust) as page:
                    if page.status == 200:
                        return
            except (urllib.error.URLError, OSError):
                time.sleep(2)
        raise UpgradeError("登录页打不开")

    def save_logs(self, target: Path) -> None:
        logs = self._try("logs", "--no-color", "--tail", "300", "app")
        if logs:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(logs)

    def replace_database(self, dump: Path, stamp: str) -> str:
        """Load the dump into a new database, then swap names. The replaced database stays."""
        self._load()
        fresh, kept = f"{self._database}_new_{stamp}", f"{self._database}_old_{stamp}"
        self._sql("postgres", f'CREATE DATABASE "{fresh}"')
        self._sql(fresh, dump.read_bytes(), "--single-transaction")
        self._sql(
            "postgres",
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            f"WHERE datname IN ('{self._database}', '{fresh}') AND pid <> pg_backend_pid()",
        )
        self._sql(
            "postgres",
            f'ALTER DATABASE "{self._database}" RENAME TO "{kept}"; '
            f'ALTER DATABASE "{fresh}" RENAME TO "{self._database}"',
            "--single-transaction",
        )
        return kept

    def repair_files(self, source: Path, rows: list[dict[str, object]]) -> int:
        """Put back files that are missing or changed. Files added since the backup stay."""
        with tempfile.TemporaryDirectory(prefix="k12-upgrade-files-") as raw:
            live, fix = Path(raw) / "live", Path(raw) / "fix"
            live.mkdir()
            fix.mkdir()
            self._compose("读不到照片和卷面文件", "cp", "app:/data/files/.", str(live))
            count = 0
            for row in rows:
                relative = safe_relative(str(row["path"]))
                here = live / relative
                if here.is_file() and sha256_file(here) == row["sha256"]:
                    continue
                (fix / relative).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / relative, fix / relative)
                count += 1
            if count:
                self._compose("照片和卷面文件没有恢复", "cp", f"{fix}/.", "app:/data/files")
                self._compose(
                    "照片和卷面文件没有恢复",
                    "run", "--rm", "--no-deps", "--user", "0", "--entrypoint", "chown", "app", "-R", _APP_USER, "/data/files",
                )
            return count

    def _load(self) -> None:
        if self._image:
            return
        config = json.loads(self._compose("编排文件读不出来", "config", "--format", "json"))
        self._image = str(config["services"]["app"].get("image") or f"{config['name']}-app:latest")
        name = self._compose("读不到数据库名", "exec", "-T", "postgres", "printenv", "POSTGRES_DB").decode("utf-8").strip()
        if is_dev_database(name) or not _DB_NAME.fullmatch(name):
            raise UpgradeError("数据库名不对，拒绝操作")
        self._database = name
        os.environ["K12_PG_DATABASE"] = name

    def _repository(self) -> str:
        head, _, tail = self._image.rpartition(":")
        return head if head and "/" not in tail else self._image

    def _id(self, service: str) -> str:
        return (self._try("ps", "-a", "-q", service) or b"").decode("utf-8").strip()

    def _sql(self, database: str, text: str | bytes, *flags: str) -> str:
        body = text if isinstance(text, bytes) else text.encode("utf-8")
        argv = [*self._base, "exec", "-T", "postgres", "psql", "-U", "k12", "-d", database, "-At", "-v", "ON_ERROR_STOP=1", *flags]
        done = run(argv, os.environ.copy(), body)
        if done.returncode != 0:
            raise UpgradeError("数据库操作没有成功")
        return done.stdout.decode("utf-8", errors="replace")

    def _try(self, *words: str) -> bytes | None:
        done = run([*self._base, *words], os.environ.copy())
        return done.stdout if done.returncode == 0 else None

    def _compose(self, failure: str, *words: str) -> bytes:
        done = run([*self._base, *words], os.environ.copy())
        if done.returncode != 0:
            raise UpgradeError(failure)
        return done.stdout

    def _out(self, argv: list[str], failure: str) -> str:
        done = run(argv, os.environ.copy())
        if done.returncode != 0:
            raise UpgradeError(failure)
        return done.stdout.decode("utf-8", errors="replace").strip()
