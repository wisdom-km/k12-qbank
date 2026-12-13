"""Joint restore drill for one scratch database and two fixture files.

The caller's database is only read to learn its name. `k12` and `postgres`
are refused. Fixture rows are written in `k12_m11_src`, dumped with the two
files as one restore point, and restored into the empty database
`k12_m11_dst` plus a new directory. This script does not migrate down and
does not write publication ports.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_LIVE = frozenset({"k12", "k12_trial", "postgres"})
_SRC = "k12_m11_src"
_DST = "k12_m11_dst"
_DRILL = frozenset({_SRC, _DST})
_ROLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PAPER = "paper-m11"
_PAGE = "file-m11-page"
_NOTE = "file-m11-note"
_CONFIRM = "confirmation-m11"


def database_name(dsn: str) -> str:
    path = urlsplit(dsn).path.lstrip("/")
    return path.split("/")[0]


def refused(name: str) -> bool:
    folded = name.casefold()
    blocked = {item.casefold() for item in _LIVE | _DRILL}
    return folded in blocked


def replace_database(dsn: str, name: str) -> str:
    if name not in _DRILL:
        raise RuntimeError("refusing to retarget")
    parts = urlsplit(dsn)
    return urlunsplit((parts.scheme, parts.netloc, "/" + name, parts.query, ""))


def _role(dsn: str) -> str:
    role = urlsplit(dsn).username or ""
    if _ROLE.fullmatch(role) is None:
        raise RuntimeError("refusing role")
    return role


def _port(dsn: str) -> str:
    port = urlsplit(dsn).port
    return str(port or 5432)


def _public(exc: BaseException) -> str:
    text = str(exc)
    if "://" in text or "password" in text.lower():
        return type(exc).__name__
    return f"{type(exc).__name__}: {text}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


class DrillContainerError(RuntimeError):
    """The drill must not choose a container."""


def requested_container(flag: str | None) -> str:
    """The command flag wins. The environment is used only when the flag is empty."""
    chosen = (flag or "").strip()
    if chosen:
        return chosen
    return os.environ.get("K12_DRILL_PG_CONTAINER", "").strip()


def _trial_container(name: str) -> bool:
    return "k12-trial-postgres" in name.casefold()


def match_host_port(ports: str, port: str) -> bool:
    """True when this Ports cell publishes host ``port`` to 5432/tcp."""
    if not port.isdigit():
        return False
    pattern = re.compile(
        rf"(?:^|[\s,])(?:\d{{1,3}}(?:\.\d{{1,3}}){{3}}|\[::\]):{re.escape(port)}->5432/tcp"
    )
    return pattern.search(ports) is not None


def _container_hint(port: str, detail: str) -> str:
    return (
        "DRILL FAIL: no single container publishes this port "
        f"({detail} for :{port}->5432/tcp). "
        "Check docker ps and pass --container or set K12_DRILL_PG_CONTAINER. "
        "Names containing k12-trial-postgres are ignored. "
        "The drill will not pick the first container."
    )


def select_container(listing: str, port: str, requested: str) -> str:
    """Return one container id, or refuse trial names, zero matches, and many matches."""
    chosen = requested.strip()
    if chosen:
        if _trial_container(chosen):
            raise DrillContainerError(
                "DRILL FAIL: refusing container "
                f"{chosen} because its name contains k12-trial-postgres"
            )
        return chosen
    matched: list[str] = []
    for raw in listing.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        ident = parts[0].strip()
        name = parts[1].strip()
        ports = "\t".join(parts[2:]).strip()
        if _trial_container(name) or _trial_container(ident):
            continue
        if match_host_port(ports, port):
            matched.append(ident)
    if len(matched) != 1:
        raise DrillContainerError(_container_hint(port, f"found {len(matched)}"))
    return matched[0]


def _listing(port: str) -> str:
    completed = subprocess.run(
        ["docker", "ps", "--format", "{{.ID}}\t{{.Names}}\t{{.Ports}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise DrillContainerError(_container_hint(port, f"docker ps exited {completed.returncode}"))
    return completed.stdout


def _container(port: str, requested: str = "") -> str:
    chosen = requested.strip()
    if chosen:
        return select_container("", port, chosen)
    return select_container(_listing(port), port, "")


def _docker(container: str, args: list[str], payload: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["docker", "exec", "-i", "-u", "postgres", container, *args],
        input=payload,
        capture_output=True,
        check=False,
    )


def _psql(container: str, database: str, statement: str) -> None:
    if database not in _DRILL and database != "postgres":
        raise RuntimeError("refusing psql target")
    completed = _docker(
        container,
        ["psql", "-d", database, "-v", "ON_ERROR_STOP=1", "-q", "-c", statement],
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(detail or "psql failed")


def _reset(container: str, name: str, role: str) -> None:
    if name not in _DRILL or _ROLE.fullmatch(role) is None:
        raise RuntimeError("refusing to reset")
    _psql(
        container,
        "postgres",
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE datname = '{name}' AND pid <> pg_backend_pid()",
    )
    _psql(container, "postgres", f"DROP DATABASE IF EXISTS {name}")
    _psql(container, "postgres", f"CREATE DATABASE {name} OWNER {role}")


def _dump(container: str, name: str) -> bytes:
    if name not in _DRILL:
        raise RuntimeError("refusing to dump")
    completed = _docker(container, ["pg_dump", "-d", name, "--no-owner", "--no-acl"])
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(detail or "pg_dump failed")
    return completed.stdout


def _restore(container: str, name: str, role: str, dump: bytes) -> None:
    if name not in _DRILL or _ROLE.fullmatch(role) is None:
        raise RuntimeError("refusing to restore")
    payload = f"SET ROLE {role};\n".encode("ascii") + dump
    completed = _docker(
        container,
        ["psql", "-d", name, "-v", "ON_ERROR_STOP=1", "-q"],
        payload,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(detail or "restore failed")


def _seed(dsn: str, page: Path, note: Path) -> tuple[str, str]:
    import psycopg

    page_digest = _sha256(page)
    note_digest = _sha256(note)
    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO papers (
                    paper_id, teacher_id, student_id, subject_id,
                    question_version_id, answer_version_id, asset_ids,
                    layout_template_id, review_version_id, file_id, status,
                    item_order, file_checksum, formula
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    _PAPER,
                    "teacher-m11",
                    "student-m11",
                    "math",
                    "qv-m11",
                    "av-m11",
                    [],
                    "sheet-m11",
                    "rv-m11",
                    _PAGE,
                    "issued",
                    [],
                    page_digest,
                    "1+1",
                ),
            )
            conn.execute(
                """
                INSERT INTO paper_pages (
                    paper_id, page_number, page_count, question_version_id,
                    answer_version_id, formula, student_id, item_order,
                    asset_ids, layout_template_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (_PAPER, 1, 1, "qv-m11", "av-m11", "1+1", "student-m11", [], [], "sheet-m11"),
            )
            conn.execute(
                """
                INSERT INTO confirmations (
                    confirmation_id, operation_key, paper_id, sub_question_id,
                    teacher_id, review_version_id, decision, fixture_answer_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (_CONFIRM, "confirm", _PAPER, "sq-m11", "teacher-m11", "rv-m11", "accept", "fix-m11"),
            )
            conn.execute(
                "INSERT INTO files (file_id, purpose, checksum) VALUES (%s, %s, %s)",
                (_PAGE, "page", page_digest),
            )
            conn.execute(
                "INSERT INTO files (file_id, purpose, checksum) VALUES (%s, %s, %s)",
                (_NOTE, "intake", note_digest),
            )
    return page_digest, note_digest


def _snapshot(dsn: str) -> dict[str, tuple[tuple[object, ...], ...]]:
    import psycopg

    statements = {
        "versions": "SELECT version FROM schema_migrations ORDER BY version",
        "papers": (
            "SELECT paper_id, student_id, file_id, file_checksum, formula "
            "FROM papers ORDER BY paper_id"
        ),
        "pages": (
            "SELECT paper_id, page_number, student_id FROM paper_pages "
            "ORDER BY paper_id, page_number"
        ),
        "confirmations": (
            "SELECT confirmation_id, paper_id, decision FROM confirmations "
            "ORDER BY confirmation_id"
        ),
        "files": "SELECT file_id, purpose, checksum FROM files ORDER BY file_id",
    }
    found: dict[str, tuple[tuple[object, ...], ...]] = {}
    with psycopg.connect(dsn) as conn:
        for key, statement in statements.items():
            rows = conn.execute(statement).fetchall()
            found[key] = tuple(tuple(row) for row in rows)
    return found


def _drop(container: str, name: str) -> None:
    if name not in _DRILL:
        raise RuntimeError("refusing to drop")
    _psql(
        container,
        "postgres",
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE datname = '{name}' AND pid <> pg_backend_pid()",
    )
    _psql(container, "postgres", f"DROP DATABASE IF EXISTS {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Joint restore drill for one scratch database.")
    parser.add_argument("--container", default=None)
    args = parser.parse_args(argv)
    started = time.perf_counter()
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    if not dsn:
        print("DRILL FAIL: K12_PG_DSN is empty")
        return 2
    name = database_name(dsn)
    if refused(name):
        print(f"DRILL FAIL: refusing database {name}")
        return 2
    try:
        container = _container(_port(dsn), requested_container(args.container))
    except DrillContainerError as exc:
        print(str(exc))
        return 2
    try:
        import psycopg

        with psycopg.connect(dsn, connect_timeout=5) as conn:
            current = conn.execute("SELECT current_database()").fetchone()
        if current is None or current[0] != name or refused(str(current[0])):
            print("DRILL FAIL: current_database refused")
            return 2
        role = _role(dsn)
    except Exception as exc:
        print(f"DRILL FAIL: {_public(exc)}")
        return 1

    root = Path(tempfile.mkdtemp(prefix="qbank-joint-"))
    try:
        _reset(container, _SRC, role)
        _reset(container, _DST, role)
        from backend.bootstrap.migrate import discover, migrate

        applied = migrate(replace_database(dsn, _SRC), ROOT, "up")
        shipped = tuple(item.version for item in discover(ROOT))
        if tuple(applied) != shipped:
            print("DRILL FAIL: source migrations are not the shipped set")
            return 1
        point = root / "restore-point"
        files = point / "files"
        files.mkdir(parents=True)
        page = files / "page.bin"
        note = files / "note.txt"
        page.write_bytes(b"m11-page-fixture")
        note.write_text("m11-note-fixture", encoding="utf-8")
        page_digest, note_digest = _seed(replace_database(dsn, _SRC), page, note)
        dump = _dump(container, _SRC)
        (point / "db.sql").write_bytes(dump)
        manifest = point / "SHA256SUMS"
        manifest.write_text(
            f"{page_digest}  page.bin\n{note_digest}  note.txt\n",
            encoding="utf-8",
        )
        before = _snapshot(replace_database(dsn, _SRC))
        _restore(container, _DST, role, dump)
        after = _snapshot(replace_database(dsn, _DST))
        if before != after:
            print("DRILL FAIL: restored rows differ")
            return 1
        restored = root / "restored-files"
        restored.mkdir()
        for item in files.iterdir():
            shutil.copy2(item, restored / item.name)
        if _sha256(restored / "page.bin") != page_digest or _sha256(restored / "note.txt") != note_digest:
            print("DRILL FAIL: restored file checksum")
            return 1
        versions = " ".join(str(row[0]) for row in before["versions"])
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        print(
            "DRILL PASS: "
            f"papers={len(before['papers'])} pages={len(before['pages'])} "
            f"confirmations={len(before['confirmations'])} file_rows={len(before['files'])} "
            f"files=2 database={_DST} elapsed_ms={elapsed_ms} migrations={versions}"
        )
        return 0
    except Exception as exc:
        print(f"DRILL FAIL: {_public(exc)}")
        return 1
    finally:
        try:
            _drop(container, _SRC)
            _drop(container, _DST)
        except Exception as exc:
            print(f"DRILL CLEANUP: {_public(exc)}")
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
