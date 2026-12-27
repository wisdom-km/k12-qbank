"""US-12 purge covers every table that names a student, and leaving the roster closes the login."""

from __future__ import annotations

import os
import re
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.practice.adapters.student_purge import purge_student_sql

_ROOT = Path(__file__).resolve().parents[2]
_ADMIN = "admin"
_ADMIN_SECRET = "admin-pass1"
_ADMIN_NEXT = "admin-pass2"
_STUDENT_SECRET = "Stud-pass1"
_COLUMNS = ("student_id", "student_ids", "target_student_ids")


class PurgeCoverageTest(unittest.TestCase):
    def test_every_table_with_a_student_column_is_purged_when_a_migration_adds_one(self) -> None:
        conn = _Recorder()
        purge_student_sql(conn, "s-any")
        touched = set(re.findall(r"(?:DELETE FROM|UPDATE)\s+(\w+)", " ".join(conn.statements)))
        self.assertEqual(_student_tables() - touched, set())


class PurgeHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(
            os.environ,
            {
                "K12_BOOTSTRAP_ADMIN_USERNAME": _ADMIN,
                "K12_BOOTSTRAP_ADMIN_PASSWORD": _ADMIN_SECRET,
                "K12_LOG_FILE": "0",
                "K12_PG_DSN": "",
                "K12_ENV": "development",
                "K12_AI_PROVIDER": "mock",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app(seed=True)

    def test_purged_student_cannot_sign_in_when_an_account_was_issued(self) -> None:
        with TestClient(self.app) as client:
            token = _first_admin_login(client)
            student_id = _student_with_login(client, token, "n01-purge")
            self.assertEqual(_login(client, "n01-purge", _STUDENT_SECRET).status_code, 200)
            token = _login(client, _ADMIN, _ADMIN_NEXT).json()["csrf_token"]
            purged = client.post(
                f"/api/admin/students/{student_id}/purge",
                json={"confirm_external_id": "n01-purge"},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(purged.status_code, 200, purged.text)
            self.assertEqual(purged.json()["files_left"], 0)
            self.assertEqual(_login(client, "n01-purge", _STUDENT_SECRET).status_code, 401)
        identity = self.app.state.loop.identity
        self.assertIsNone(identity.links.by_student(student_id))
        self.assertIsNone(identity.users.by_username("n01-purge"))

    def test_archived_student_loses_the_open_session_when_the_roster_closes(self) -> None:
        with TestClient(self.app) as admin, TestClient(self.app) as student:
            token = _first_admin_login(admin)
            student_id = _student_with_login(admin, token, "n01-leave")
            self.assertEqual(_login(student, "n01-leave", _STUDENT_SECRET).status_code, 200)
            self.assertEqual(student.get("/api/session").status_code, 200)
            archived = admin.post(
                f"/api/students/{student_id}/archive",
                json={},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(archived.status_code, 200, archived.text)
            self.assertEqual(student.get("/api/session").status_code, 401)
            self.assertEqual(_login(student, "n01-leave", _STUDENT_SECRET).status_code, 401)


class PurgePgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_no_row_keeps_the_student_when_the_purge_commits(self) -> None:
        import psycopg

        from backend.bootstrap.migrate import migrate

        migrate(self.dsn, _ROOT, "up")
        mark = uuid.uuid4().hex[:10]
        gone, kept = f"s-gone-{mark}", f"s-kept-{mark}"
        with psycopg.connect(self.dsn) as conn:
            _user(conn, f"u-admin-{mark}", "admin")
            for student_id in (gone, kept):
                _plant(conn, student_id, f"u-admin-{mark}")
            conn.commit()
            freed = purge_student_sql(conn, gone)
            conn.commit()
            self.assertEqual(freed, [f"cact-{gone}"])
            for table, column in _columns(conn):
                left = _count(conn, table, column, gone)
                self.assertEqual(left, 0, f"{table}.{column}")
            self.assertEqual(_scalar(conn, "SELECT count(*) FROM users WHERE user_id = %s", f"u-{gone}"), 0)
            self.assertEqual(_scalar(conn, "SELECT count(*) FROM sessions WHERE user_id = %s", f"u-{gone}"), 0)
            self.assertEqual(_scalar(conn, "SELECT count(*) FROM mistake_events WHERE mistake_id = %s", f"m-{gone}"), 0)
            self.assertEqual(
                _scalar(conn, "SELECT count(*) FROM roster_import_apply WHERE operation_key = %s", f"imp-{gone}"), 0
            )
            for table in ("students", "mistake_records", "student_account_links", "teaching_courses", "sessions"):
                column = {"teaching_courses": "student_ids", "sessions": "user_id"}.get(table, "student_id")
                value = f"u-{kept}" if table == "sessions" else kept
                self.assertEqual(_count(conn, table, column, value), 1, table)
            purge_student_sql(conn, kept)
            conn.execute("DELETE FROM teaching_sessions WHERE session_id = ANY(%s)", ([f"tses-{gone}", f"tses-{kept}"],))


class _Recorder:
    """Records SQL. Each lookup answers with one row so no branch is skipped."""

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.rowcount = 0

    def execute(self, statement: str, params: tuple[object, ...] = ()) -> _Recorder:
        del params
        self.statements.append(statement)
        return self

    def fetchall(self) -> list[tuple[str, str]]:
        return [("id-1", "file-1")]

    def fetchone(self) -> tuple[str]:
        return ("user-1",)


def _student_tables() -> set[str]:
    found: set[str] = set()
    for path in sorted((_ROOT / "backend").glob("*/migrations/V*.sql")):
        if path.name.endswith(".down.sql"):
            continue
        text = path.read_text(encoding="utf-8")
        for name, body in re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+) \((.*?)\n\);", text, re.S):
            if re.search(r"^\s+(?:" + "|".join(_COLUMNS) + r")\s", body, re.M):
                found.add(name)
    assert len(found) > 15, found
    return found


def _columns(conn: object) -> list[tuple[str, str]]:
    rows = conn.execute(  # type: ignore[attr-defined]
        """
        SELECT table_name, column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND column_name = ANY(%s)
        """,
        (list(_COLUMNS),),
    ).fetchall()
    return [(str(row[0]), str(row[1])) for row in rows]


def _count(conn: object, table: str, column: str, value: str) -> int:
    clause = f"%s = ANY({column})" if column.endswith("_ids") else f"{column} = %s"
    return _scalar(conn, f"SELECT count(*) FROM {table} WHERE {clause}", value)


def _scalar(conn: object, statement: str, value: str) -> int:
    return int(conn.execute(statement, (value,)).fetchone()[0])  # type: ignore[attr-defined]


def _user(conn: object, user_id: str, role: str) -> None:
    conn.execute(  # type: ignore[attr-defined]
        """
        INSERT INTO users (user_id, username, role, status, password_hash, password_algo, created_at, updated_at)
        VALUES (%s, %s, %s, 'active', 'hash', 'argon2id', now(), now())
        """,
        (user_id, user_id, role),
    )


def _plant(conn: object, student_id: str, creator_id: str) -> None:
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    user_id = f"u-{student_id}"
    run = conn.execute  # type: ignore[attr-defined]
    _user(conn, user_id, "student")
    run(
        """
        INSERT INTO sessions (session_id, user_id, csrf_token, issued_at, last_seen_at, expires_at,
                              user_agent_hash, ip_hash)
        VALUES (%s, %s, 'c', %s, %s, %s, 'a', 'i')
        """,
        (str(uuid.uuid4()), user_id, now, now, now),
    )
    run(
        """
        INSERT INTO students (student_id, external_id, name, grade, subject_id, status, created_by, created_at, updated_at)
        VALUES (%s, %s, 'n', '', 'math', 'active', %s, %s, %s)
        """,
        (student_id, f"e-{student_id}", creator_id, now, now),
    )
    run(
        "INSERT INTO student_account_links VALUES (%s, %s, 'active', 'admin', %s, NULL)",
        (student_id, user_id, now),
    )
    run(
        "INSERT INTO student_portal_grants (student_id, subject_id, updated_by, updated_at) VALUES (%s, 'math', 't', %s)",
        (student_id, now),
    )
    run(
        """
        INSERT INTO mistake_records (mistake_id, student_id, subject_id, source_paper_id, source_order_no,
                                     source_question_version_id, source_decision_id, first_verdict, created_at)
        VALUES (%s, %s, 'math', %s, 1, 'q', 'd', 'incorrect', %s)
        """,
        (f"m-{student_id}", student_id, f"p-{student_id}", now),
    )
    run(
        "INSERT INTO mistake_events (event_id, mistake_id, event_type, occurred_at) VALUES (%s, %s, 'mistake_recorded', %s)",
        (f"me-{student_id}", f"m-{student_id}", now),
    )
    run(
        "INSERT INTO student_create_key VALUES ('admin', %s, 'digest', %s, %s)",
        (f"key-{student_id}", student_id, now),
    )
    run(
        "INSERT INTO roster_import_apply VALUES ('admin', %s, 'tok', %s, %s)",
        (f"imp-{student_id}", f'{{"rows": [{{"external_id": "e-{student_id}"}}]}}', now),
    )
    run(
        """
        INSERT INTO teaching_courses (course_id, subject_id, title, teacher_id, student_ids, status, created_at)
        VALUES (%s, 'math', 'c', 't', %s, 'active', %s)
        """,
        (f"course-{student_id}", [student_id], now),
    )
    session_id = f"tses-{student_id}"
    run(
        """
        INSERT INTO teaching_sessions (session_id, course_id, subject_id, teacher_id, title, scheduled_on,
                                       duration_minutes, status, created_at)
        VALUES (%s, %s, 'math', 't', 's', '2026-12-27', 60, 'planned', %s)
        """,
        (session_id, f"course-{student_id}", now),
    )
    run(
        """
        INSERT INTO classroom_activities (activity_id, session_id, subject_id, title, delivery_mode,
                                          question_version_id, target_student_ids, created_by, created_at)
        VALUES (%s, %s, 'math', 'a', 'common', 'q', %s, 't', %s)
        """,
        (f"act-{student_id}", session_id, [student_id], now),
    )
    run(
        """
        INSERT INTO classroom_responses (response_id, activity_id, session_id, student_id, participation_kind,
                                         evidence_file_id, created_at)
        VALUES (%s, %s, %s, %s, 'answered', %s, %s)
        """,
        (f"res-{student_id}", f"act-{student_id}", session_id, student_id, f"cact-{student_id}", now),
    )


def _login(client: TestClient, username: str, secret: str) -> object:
    return client.post("/api/login", json={"username": username, "secret": secret})


def _first_admin_login(client: TestClient) -> str:
    token = _login(client, _ADMIN, _ADMIN_SECRET).json()["csrf_token"]
    changed = client.post(
        "/api/account/password",
        json={"old_secret": _ADMIN_SECRET, "new_secret": _ADMIN_NEXT},
        headers={"X-K12-CSRF": token},
    )
    assert changed.status_code == 200, changed.text
    return str(_login(client, _ADMIN, _ADMIN_NEXT).json()["csrf_token"])


def _student_with_login(client: TestClient, token: str, external_id: str) -> str:
    headers = {"X-K12-CSRF": token}
    created = client.post(
        "/api/students",
        json={"external_id": external_id, "name": "测试生", "class_name": "1班", "subject_ids": ["math"], "grade_code": 7},
        headers=headers,
    )
    assert created.status_code == 200, created.text
    student_id = str(created.json()["student_id"])
    issued = client.post(
        f"/api/admin/students/{student_id}/account",
        json={"login_name": external_id, "secret": _STUDENT_SECRET},
        headers=headers,
    )
    assert issued.status_code == 200, issued.text
    return student_id


if __name__ == "__main__":
    unittest.main()
