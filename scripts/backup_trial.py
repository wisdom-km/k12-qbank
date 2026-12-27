"""Joint trial backup: database dump, K12_FILE_DIR bytes, and a SHA-256 manifest.

Encryption is on unless --no-encrypt is passed. The passphrase comes from
K12_BACKUP_PASSPHRASE or an interactive prompt. It is not written to argv or logs.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.trial_bundle import (  # noqa: E402
    database_name,
    is_dev_database,
    openssl_convert,
    pg_env,
    redact,
    run,
    sha256_file,
    split_dsn,
    which,
)


NOTE_NAME = "last-backup.json"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _require_phrase(encrypt: bool) -> str:
    if not encrypt:
        return ""
    phrase = os.environ.get("K12_BACKUP_PASSPHRASE", "")
    if not phrase and sys.stdin.isatty() and sys.stdout.isatty():
        phrase = getpass.getpass("K12_BACKUP_PASSPHRASE: ")
    if not phrase:
        print("K12_BACKUP_PASSPHRASE is required", file=sys.stderr)
        raise SystemExit(2)
    return phrase


def _compose_argv(program: str, compose_file: str, env_file: str) -> list[str]:
    command = [program, "compose"]
    if env_file:
        command.extend(["--env-file", env_file])
    command.extend(["-f", compose_file])
    return command


def _reject_env_file(env_file: str, compose_file: str) -> int | None:
    if not env_file:
        return None
    if not compose_file:
        print("--env-file needs --compose-file", file=sys.stderr)
        return 2
    if not Path(env_file).is_file():
        print("--env-file is missing", file=sys.stderr)
        return 2
    return None


def _dump_sql(work: Path, args: argparse.Namespace) -> Path:
    dest = work / "db.sql"
    if args.compose_file:
        name = os.environ.get("K12_PG_DATABASE", "").strip() or "k12_trial"
        if is_dev_database(name):
            print("BACKUP REFUSED: database k12", file=sys.stderr)
            raise SystemExit(2)
        program = which("docker")
        completed = run(
            [
                *_compose_argv(program, args.compose_file, args.env_file),
                "exec",
                "-T",
                "postgres",
                "pg_dump",
                "-U",
                "k12",
                "-d",
                name,
                "--format=plain",
            ],
            os.environ.copy(),
        )
        if completed.returncode != 0:
            detail = completed.stderr.decode("utf-8", errors="replace").strip()
            print(redact(detail, [os.environ.get("K12_BACKUP_PASSPHRASE", "")]) or "pg_dump_failed", file=sys.stderr)
            raise SystemExit(1)
        dest.write_bytes(completed.stdout)
        return dest
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    if not dsn:
        print("K12_PG_DSN is required", file=sys.stderr)
        raise SystemExit(2)
    try:
        fields = split_dsn(dsn)
    except RuntimeError:
        print("K12_PG_DSN is invalid", file=sys.stderr)
        raise SystemExit(2) from None
    if is_dev_database(fields["name"]):
        print("BACKUP REFUSED: database k12", file=sys.stderr)
        raise SystemExit(2)
    program = which("pg_dump")
    completed = run([program, "--format=plain"], pg_env(os.environ.copy(), fields))
    if completed.returncode != 0:
        print("pg_dump_failed", file=sys.stderr)
        raise SystemExit(1)
    dest.write_bytes(completed.stdout)
    return dest


def _list_files(root: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file() and not item.is_symlink()):
        relative = path.relative_to(root).as_posix()
        if ".." in Path(relative).parts:
            continue
        rows.append({"path": relative, "size": path.stat().st_size, "sha256": sha256_file(path)})
    return rows


def _snapshot(source: Path, dest: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    if not source.exists():
        return rows
    for path in sorted(item for item in source.rglob("*") if item.is_file() and not item.is_symlink()):
        relative = path.relative_to(source).as_posix()
        if ".." in Path(relative).parts:
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        rows.append({"path": relative, "size": target.stat().st_size, "sha256": sha256_file(target)})
    return rows


def _files_from_compose(compose_file: str, env_file: str, dest: Path) -> None:
    program = which("docker")
    dest.mkdir(parents=True, exist_ok=True)
    completed = run(
        [
            *_compose_argv(program, compose_file, env_file),
            "cp",
            "app:/data/files/.",
            str(dest),
        ],
        os.environ.copy(),
    )
    if completed.returncode != 0:
        print("file_export_failed", file=sys.stderr)
        raise SystemExit(1)


def note_backup(out_dir: Path, compose_file: str, env_file: str) -> bool:
    """Tell the app when the last good backup was made and how full this computer is.

    A container on Docker Desktop sees a virtual disk, so the free space is measured here.
    A note that cannot be saved never fails the backup.
    """
    row = {
        "schema_version": 1,
        "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "free_bytes": min(shutil.disk_usage(place).free for place in (out_dir, tempfile.gettempdir())),
    }
    text = json.dumps(row) + "\n"
    if not compose_file:
        log_dir = os.environ.get("K12_LOG_DIR", "").strip()
        if log_dir and Path(log_dir).is_dir():
            (Path(log_dir) / NOTE_NAME).write_text(text, encoding="utf-8")
        return True
    with tempfile.TemporaryDirectory(prefix="k12-backup-note-") as raw:
        note = Path(raw) / NOTE_NAME
        note.write_text(text, encoding="utf-8")
        note.chmod(0o644)  # The app runs as another user and only reads it.
        done = run(
            [*_compose_argv(which("docker"), compose_file, env_file), "cp", str(note), f"app:/data/logs/{NOTE_NAME}"],
            os.environ.copy(),
        )
    if done.returncode != 0:
        print("backup note not saved: the admin page keeps showing the older backup", file=sys.stderr)
    return done.returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Back up the trial database and file directory together.")
    parser.add_argument("--out-dir", default="var/backups")
    parser.add_argument("--compose-file", default="")
    parser.add_argument("--env-file", default="")
    parser.add_argument("--files-from-compose", action="store_true")
    parser.add_argument("--encrypt", dest="encrypt", action="store_true", default=True)
    parser.add_argument("--no-encrypt", dest="encrypt", action="store_false")
    parser.add_argument("--no-note", action="store_true", help="the caller checks the backup and notes it")
    args = parser.parse_args(argv)
    rejected = _reject_env_file(args.env_file, args.compose_file)
    if rejected:
        return rejected
    phrase = _require_phrase(args.encrypt)
    if phrase:
        os.environ["K12_BACKUP_PASSPHRASE"] = phrase
    raw_dir = os.environ.get("K12_FILE_DIR", "").strip()
    if not args.files_from_compose and not raw_dir:
        print("K12_FILE_DIR is required", file=sys.stderr)
        return 2
    out_dir = Path(args.out_dir)
    with tempfile.TemporaryDirectory(prefix="k12-trial-backup-") as raw:
        work = Path(raw)
        dump = _dump_sql(work, args)
        files_root = work / "files"
        files_root.mkdir()
        if args.files_from_compose:
            if not args.compose_file:
                print("--files-from-compose needs --compose-file", file=sys.stderr)
                return 2
            _files_from_compose(args.compose_file, args.env_file, files_root)
            rows = _list_files(files_root)
        else:
            source = Path(raw_dir)
            if not source.is_dir():
                print("K12_FILE_DIR is required", file=sys.stderr)
                return 2
            rows = _snapshot(source, files_root)
        manifest = {
            "schema_version": 1,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "database_dump": "db.sql",
            "database_sha256": sha256_file(dump),
            "file_count": len(rows),
            "files": rows,
        }
        manifest_path = work / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        archive = work / f"k12-trial-{_stamp()}.tar.gz"
        with tarfile.open(archive, "w:gz") as packed:
            packed.add(dump, arcname="db.sql")
            packed.add(manifest_path, arcname="manifest.json")
            packed.add(files_root, arcname="files")
        out_dir.mkdir(parents=True, exist_ok=True)
        if args.encrypt:
            final = out_dir / (archive.name + ".enc")
            try:
                openssl_convert(archive, final, decrypt=False)
            except RuntimeError as exc:
                final.unlink(missing_ok=True)
                print(redact(str(exc), [phrase]), file=sys.stderr)
                return 1
            archive.unlink(missing_ok=True)
        else:
            final = out_dir / archive.name
            shutil.copyfile(archive, final)
        if not args.no_note:
            note_backup(out_dir, args.compose_file, args.env_file)
        print(f"BACKUP PASS encrypted={'yes' if args.encrypt else 'no'} files={len(rows)} archive={final}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
