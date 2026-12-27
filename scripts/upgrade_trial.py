"""Upgrade the trial stack with one command. A failed upgrade puts the old version and its data back.

Order: build, stop the site, back up, check the backup, start the new version, check it.
The site is stopped before the backup, so the backup holds everything that was saved.
Nothing is deleted. A rollback renames the database it replaces and keeps it.

Exit codes: 0 done, 1 failed and the old version is running again, 2 refused with nothing
changed, 3 needs a person.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import backup_trial, restore_trial  # noqa: E402
from scripts.trial_bundle import openssl_convert, which  # noqa: E402
from scripts.trial_stack import Stack, UpgradeError  # noqa: E402

DONE, ROLLED_BACK, REFUSED, NEEDS_PERSON = 0, 1, 2, 3
_STAMP = re.compile(r"^\d{8}t\d{6}$")


def say(text: str) -> None:
    print(text, flush=True)


def upgrade(stack: Stack, make_backup: Callable[[], Path], state_dir: Path, stamp: str) -> int:
    tag = "before-" + stamp
    try:
        say("1/6 检查当前环境")
        stack.preflight()
        old_image = stack.current_image()
        stack.tag(old_image, tag)
        say("2/6 构建新版本，网站照常使用")
        stack.build()
    except UpgradeError as exc:
        say(f"没有升级，网站没有受影响：{exc}")
        return REFUSED
    archive: Path | None = None
    try:
        say("3/6 暂停网站")
        stack.stop_site()
        say("4/6 备份并校验")
        archive = make_backup()
        _remember(state_dir, {"stamp": stamp, "image": tag, "archive": str(archive), "status": "started"})
        say("5/6 启动新版本，执行数据库迁移")
        stack.start_app()
        stack.wait_ready()
        say("6/6 打开网站并检查登录页")
        stack.start_web()
        stack.check_web()
    except (UpgradeError, OSError, KeyboardInterrupt) as exc:
        say(f"升级失败：{exc or '被中断'}")
        stack.save_logs(state_dir / f"failed-{stamp}.log")
        if archive is None:
            return _resume(stack)
        return roll_back(stack, archive, tag, state_dir, stamp)
    _remember(state_dir, {"stamp": stamp, "image": tag, "archive": str(archive), "status": "done"})
    say(f"升级完成。备份在 {archive}")
    say("以后如果发现严重问题，可以回到升级前：python scripts/upgrade_trial.py --rollback")
    return DONE


def _resume(stack: Stack) -> int:
    """The new version never started, so the data is untouched. Start what was there."""
    try:
        stack.resume_old()
        stack.wait_ready()
        stack.start_web()
        stack.check_web()
    except (UpgradeError, OSError) as exc:
        say(f"旧版本也没有启动：{exc}。数据没有改动，请联系维护人员。")
        return NEEDS_PERSON
    say("已重新启动旧版本，数据没有改动。")
    return ROLLED_BACK


def roll_back(stack: Stack, archive: Path, tag: str, state_dir: Path, stamp: str) -> int:
    say("正在恢复升级前的数据和旧版本")
    try:
        stack.stop_site()
        with opened(archive) as (bundle, manifest):
            kept = stack.replace_database(bundle / "db.sql", stamp)
            stack.repair_files(bundle / "files", manifest["files"])  # type: ignore[arg-type]
        stack.use_image(tag)
        stack.start_app()
        stack.wait_ready()
        stack.start_web()
        stack.check_web()
    except (UpgradeError, OSError, RuntimeError, tarfile.TarError, ValueError) as exc:
        say(f"自动恢复没有完成：{exc}")
        say(f"备份还在：{archive}。旧版本镜像标签：{tag}。请不要删除任何数据，联系维护人员。")
        return NEEDS_PERSON
    _remember(state_dir, {"stamp": stamp, "image": tag, "archive": str(archive), "status": "rolled_back"})
    say(f"已回到升级前的版本和数据。被替换的数据库保留为 {kept}，没有删除。")
    return ROLLED_BACK


@contextmanager
def opened(archive: Path) -> Iterator[tuple[Path, dict[str, object]]]:
    """Decrypt, unpack and check every hash."""
    with tempfile.TemporaryDirectory(prefix="k12-upgrade-") as raw:
        work = Path(raw)
        packed = work / "bundle.tar.gz"
        openssl_convert(archive, packed, decrypt=True)
        bundle = work / "bundle"
        bundle.mkdir()
        with tarfile.open(packed, "r:gz") as tar:
            tar.extractall(bundle, filter="data")
        yield bundle, restore_trial._verify(bundle)


def backup_maker(compose_file: str, env_file: str, out_dir: Path) -> Callable[[], Path]:
    def make() -> Path:
        before = set(out_dir.glob("*.tar.gz.enc")) if out_dir.exists() else set()
        argv = ["--compose-file", compose_file, "--files-from-compose", "--out-dir", str(out_dir), "--no-note"]
        if env_file:
            argv += ["--env-file", env_file]
        try:
            code = backup_trial.main(argv)
        except SystemExit as exc:
            code = exc.code
        fresh = sorted((set(out_dir.glob("*.tar.gz.enc")) if out_dir.exists() else set()) - before)
        if code != 0 or len(fresh) != 1:
            raise UpgradeError("备份没有完成")
        try:
            with opened(fresh[0]):
                pass
        except (RuntimeError, OSError, tarfile.TarError, ValueError) as exc:
            raise UpgradeError(f"备份校验没有通过（{exc}）") from exc
        backup_trial.note_backup(out_dir, compose_file, env_file)
        return fresh[0]

    return make


def back_up_only(stack: Stack, make_backup: Callable[[], Path]) -> int:
    """The site keeps running. Work saved while this runs is in the next backup."""
    say("1/2 检查当前环境")
    stack.preflight()
    say("2/2 备份并校验，网站照常使用")
    archive = make_backup()
    say(f"备份完成，已校验。文件在 {archive.resolve()}")
    say("请再存一份到别的电脑或移动硬盘。口令另外保管，忘了就打不开。")
    return DONE


def ask_passphrase(confirm: bool) -> bool:
    if os.environ.get("K12_BACKUP_PASSPHRASE"):
        return True
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        say("请直接在窗口里运行，或先设置环境变量 K12_BACKUP_PASSPHRASE。")
        return False
    first = getpass.getpass("备份口令（输入时不显示）：")
    if confirm and first != getpass.getpass("再输入一次："):
        say("两次输入不一样，没有开始。")
        return False
    if not first:
        say("口令不能为空。")
        return False
    os.environ["K12_BACKUP_PASSPHRASE"] = first
    return True


@contextmanager
def only_one(state_dir: Path) -> Iterator[None]:
    state_dir.mkdir(parents=True, exist_ok=True)
    lock = state_dir / "running.lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise UpgradeError(f"另一次升级正在进行。确认没有的话，删除 {lock} 再试") from None
    os.close(handle)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def _remember(state_dir: Path, row: dict[str, str]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "last.json").write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _last(state_dir: Path) -> dict[str, str]:
    try:
        row = json.loads((state_dir / "last.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise UpgradeError("没有找到上一次升级的记录") from None
    if not Path(str(row.get("archive") or "")).is_file() or not str(row.get("image") or "").startswith("before-"):
        raise UpgradeError("上一次升级的备份或旧版本找不到了")
    return row


def _pull() -> None:
    done = subprocess.run([which("git"), "-C", str(ROOT), "pull", "--ff-only"], capture_output=True, check=False)
    if done.returncode != 0:
        raise UpgradeError("新代码没有取下来。请检查网络，以及本机代码有没有改动")


def _manual_rollback(stack: Stack, state_dir: Path, stamp: str, assume_yes: bool) -> int:
    row = _last(state_dir)
    if row.get("status") == "rolled_back":
        raise UpgradeError("上一次升级已经回退过了")
    if not assume_yes:
        say(f"将回到 {row['stamp']} 升级前的版本和数据。升级之后录入的内容会从网站上消失，但旧库会改名保留。")
        if input("确定回退请输入 yes：").strip().lower() != "yes":
            say("没有回退。")
            return REFUSED
    if not ask_passphrase(confirm=False):
        return REFUSED
    try:
        with opened(Path(row["archive"])):
            pass
    except (RuntimeError, OSError, tarfile.TarError, ValueError):
        raise UpgradeError("备份打不开，请检查口令。网站没有受影响") from None
    code = roll_back(stack, Path(row["archive"]), row["image"], state_dir, stamp)
    return DONE if code == ROLLED_BACK else code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Back up, upgrade, check, and go back when the check fails.")
    parser.add_argument("--compose-file", default="docker/compose.trial.yml")
    parser.add_argument("--env-file", default=".env.trial")
    parser.add_argument("--out-dir", default="var/backups")
    parser.add_argument("--state-dir", default="var/upgrade")
    parser.add_argument("--pull", action="store_true", help="fetch the new code first (fast-forward only)")
    parser.add_argument("--rollback", action="store_true", help="go back to the state before the last upgrade")
    parser.add_argument("--backup-only", action="store_true", help="back up and check, without an upgrade")
    parser.add_argument("--yes", action="store_true", help="do not ask before a rollback")
    args = parser.parse_args(argv)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S")
    state_dir = Path(args.state_dir)
    try:
        for name in ("docker", "openssl"):
            try:
                which(name)
            except RuntimeError:
                raise UpgradeError(f"找不到 {name}。安装后重新打开窗口再试") from None
        for path in (args.compose_file, args.env_file):
            if path and not Path(path).is_file():
                raise UpgradeError(f"找不到 {path}")
        with only_one(state_dir):
            stack = Stack(args.compose_file, args.env_file)
            if args.rollback:
                return _manual_rollback(stack, state_dir, stamp, args.yes)
            if not ask_passphrase(confirm=True):
                return REFUSED
            maker = backup_maker(args.compose_file, args.env_file, Path(args.out_dir))
            if args.backup_only:
                return back_up_only(stack, maker)
            if args.pull:
                _pull()
            return upgrade(stack, maker, state_dir, stamp)
    except UpgradeError as exc:
        say(f"没有完成：{exc}" if args.backup_only else f"没有开始：{exc}")
        return REFUSED


if __name__ == "__main__":
    raise SystemExit(main())
