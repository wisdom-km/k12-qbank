"""PostgreSQL stores. SQL stays in this file. Connections come from the caller."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from psycopg.errors import UniqueViolation

from backend.identity.application.conflict import Conflict
from backend.identity.domain.records import AuditRecord, Grant, Session, Student, User

_USER = """
user_id, username, role, status, password_hash, password_algo, created_at, updated_at, disabled_at, must_change_password,
student_roster_scope, can_view_all_subjects
"""
_STUDENT = """
student_id, external_id, name, grade, subject_id, status, created_by, created_at, updated_at, class_name,
entry_grade_code, entry_academic_year, enrolled_on, grade_offset, auto_promote
"""
_GRANT = """
grant_id, teacher_id, student_id, subject_id, granted_by, granted_at, revoked_at
"""
_SESSION = """
session_id, user_id, csrf_token, issued_at, last_seen_at, expires_at, revoked_at, user_agent_hash, ip_hash
"""


class PgUsers:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def by_id(self, user_id: str) -> User | None:
        return _one(self._conn, f"SELECT {_USER} FROM users WHERE user_id = %s", (user_id,), _user)

    def by_username(self, username: str) -> User | None:
        return _one(self._conn, f"SELECT {_USER} FROM users WHERE username = %s", (username,), _user)

    def count_role(self, role: str) -> int:
        return _count(self._conn, "SELECT count(*) FROM users WHERE role = %s", (role,))

    def insert(self, user: User) -> None:
        _write(
            self._conn,
            f"INSERT INTO users ({_USER}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                user.user_id,
                user.username,
                user.role,
                user.status,
                user.password_hash,
                user.password_algo,
                user.created_at,
                user.updated_at,
                user.disabled_at,
                user.must_change_password,
                user.student_roster_scope,
                user.can_view_all_subjects,
            ),
        )

    def update_password(self, user_id: str, password_hash: str, algo: str, at: datetime) -> None:
        self._conn.execute(
            """
            UPDATE users
            SET password_hash = %s, password_algo = %s, updated_at = %s
            WHERE user_id = %s
            """,
            (password_hash, algo, at, user_id),
        )

    def set_status(self, user_id: str, status: str, at: datetime, disabled_at: datetime | None) -> None:
        self._conn.execute(
            """
            UPDATE users SET status = %s, updated_at = %s, disabled_at = %s WHERE user_id = %s
            """,
            (status, at, disabled_at, user_id),
        )

    def count_active(self, role: str) -> int:
        return _count(self._conn, "SELECT count(*) FROM users WHERE role = %s AND status = 'active'", (role,))

    def set_role(self, user_id: str, role: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE users SET role = %s, updated_at = %s WHERE user_id = %s",
            (role, at, user_id),
        )

    def set_must_change(self, user_id: str, value: bool, at: datetime) -> None:
        self._conn.execute(
            "UPDATE users SET must_change_password = %s, updated_at = %s WHERE user_id = %s",
            (value, at, user_id),
        )

    def set_roster_flags(self, user_id: str, scope: str, can_view_all: bool, at: datetime) -> None:
        self._conn.execute(
            """
            UPDATE users
            SET student_roster_scope = %s, can_view_all_subjects = %s, updated_at = %s
            WHERE user_id = %s
            """,
            (scope, can_view_all, at, user_id),
        )

    def list_role(self, role: str) -> tuple[User, ...]:
        return _many(self._conn, f"SELECT {_USER} FROM users WHERE role = %s ORDER BY username", (role,), _user)


class PgStudents:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def by_id(self, student_id: str) -> Student | None:
        return _one(self._conn, f"SELECT {_STUDENT} FROM students WHERE student_id = %s", (student_id,), _student)

    def by_external_id(self, external_id: str) -> Student | None:
        return _one(
            self._conn,
            f"SELECT {_STUDENT} FROM students WHERE external_id = %s",
            (external_id,),
            _student,
        )

    def insert(self, student: Student) -> None:
        _write(
            self._conn,
            f"INSERT INTO students ({_STUDENT}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            _student_params(student),
        )

    def update(self, student: Student) -> None:
        _write(
            self._conn,
            """
            UPDATE students
            SET external_id = %s, name = %s, grade = %s, subject_id = %s, class_name = %s, updated_at = %s,
                entry_grade_code = %s, entry_academic_year = %s, enrolled_on = %s,
                grade_offset = %s, auto_promote = %s
            WHERE student_id = %s
            """,
            (
                student.external_id,
                student.name or None,
                student.grade,
                student.subject_id,
                student.class_name or "",
                student.updated_at,
                student.entry_grade_code,
                student.entry_academic_year,
                student.enrolled_on,
                student.grade_offset,
                student.auto_promote,
                student.student_id,
            ),
        )

    def set_status(self, student_id: str, status: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE students SET status = %s, updated_at = %s WHERE student_id = %s",
            (status, at, student_id),
        )

    def list_all(self) -> tuple[Student, ...]:
        return _many(self._conn, f"SELECT {_STUDENT} FROM students ORDER BY created_at", (), _student)


class PgGrants:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def active(self, teacher_id: str, student_id: str, subject_id: str) -> Grant | None:
        return _one(
            self._conn,
            f"""
            SELECT {_GRANT} FROM teacher_grants
            WHERE teacher_id = %s AND student_id = %s AND subject_id = %s AND revoked_at IS NULL
            """,
            (teacher_id, student_id, subject_id),
            _grant,
        )

    def by_id(self, grant_id: str) -> Grant | None:
        return _one(self._conn, f"SELECT {_GRANT} FROM teacher_grants WHERE grant_id = %s", (grant_id,), _grant)

    def insert(self, grant: Grant) -> None:
        _write(
            self._conn,
            f"INSERT INTO teacher_grants ({_GRANT}) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                grant.grant_id,
                grant.teacher_id,
                grant.student_id,
                grant.subject_id,
                grant.granted_by,
                grant.granted_at,
                grant.revoked_at,
            ),
        )

    def revoke(self, grant_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE teacher_grants SET revoked_at = %s WHERE grant_id = %s AND revoked_at IS NULL",
            (at, grant_id),
        )

    def revoke_student(self, student_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE teacher_grants SET revoked_at = %s WHERE student_id = %s AND revoked_at IS NULL",
            (at, student_id),
        )

    def list_all(self) -> tuple[Grant, ...]:
        return _many(self._conn, f"SELECT {_GRANT} FROM teacher_grants ORDER BY granted_at", (), _grant)

    def ever(self, teacher_id: str, student_id: str) -> bool:
        return _count(
            self._conn,
            """
            SELECT count(*) FROM teacher_grants
            WHERE teacher_id = %s AND student_id = %s
            """,
            (teacher_id, student_id),
        ) > 0


class PgSessions:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def put(self, session: Session) -> None:
        self._conn.execute(
            f"INSERT INTO sessions ({_SESSION}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                session.session_id,
                session.user_id,
                session.csrf_token,
                session.issued_at,
                session.last_seen_at,
                session.expires_at,
                session.revoked_at,
                session.user_agent_hash,
                session.ip_hash,
            ),
        )

    def get(self, session_id: str) -> Session | None:
        return _one(self._conn, f"SELECT {_SESSION} FROM sessions WHERE session_id = %s", (session_id,), _session)

    def revoke(self, session_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE sessions SET revoked_at = %s WHERE session_id = %s AND revoked_at IS NULL",
            (at, session_id),
        )

    def revoke_user(self, user_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE sessions SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
            (at, user_id),
        )

    def revoke_others(self, user_id: str, keep_session_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE sessions SET revoked_at = %s WHERE user_id = %s AND session_id <> %s AND revoked_at IS NULL",
            (at, user_id, keep_session_id),
        )

    def revoke_unexpired(self, user_id: str, at: datetime) -> int:
        cursor = self._conn.execute(
            """
            UPDATE sessions
            SET revoked_at = %s
            WHERE user_id = %s AND revoked_at IS NULL AND expires_at > %s
            """,
            (at, user_id, at),
        )
        return int(cursor.rowcount)

    def trim_active(self, user_id: str, cap: int, at: datetime) -> int:
        cursor = self._conn.execute(
            """
            WITH ranked AS (
                SELECT session_id,
                       row_number() OVER (
                           ORDER BY last_seen_at DESC, issued_at DESC, session_id DESC
                       ) AS rank
                FROM sessions
                WHERE user_id = %s AND revoked_at IS NULL AND expires_at > %s
            )
            UPDATE sessions
            SET revoked_at = %s
            WHERE session_id IN (SELECT session_id FROM ranked WHERE rank > %s)
            """,
            (user_id, at, at, cap),
        )
        return int(cursor.rowcount)

    def list_unexpired(self, user_id: str, at: datetime) -> tuple[Session, ...]:
        return _many(
            self._conn,
            f"""
            SELECT {_SESSION} FROM sessions
            WHERE user_id = %s AND revoked_at IS NULL AND expires_at > %s
            ORDER BY last_seen_at DESC
            """,
            (user_id, at),
            _session,
        )

    def touch(self, session_id: str, at: datetime) -> None:
        self._conn.execute(
            "UPDATE sessions SET last_seen_at = %s WHERE session_id = %s",
            (at, session_id),
        )


class PgAttempts:
    """Each call commits on its own connection so a refused login still counts."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    def add(self, username_hash: str, ip_hash: str, at: datetime, outcome: str, reason_code: str) -> None:
        _pooled(
            self._pool,
            """
            INSERT INTO login_attempts (username_hash, ip_hash, attempted_at, outcome, reason_code)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (username_hash, ip_hash, at, outcome, reason_code or None),
        )

    def count_fails(self, username_hash: str, since: datetime) -> int:
        return _pooled_count(
            self._pool,
            """
            SELECT count(*) FROM login_attempts
            WHERE username_hash = %s AND outcome = 'fail' AND attempted_at >= %s
            """,
            (username_hash, since),
        )

    def count_ip(self, ip_hash: str, since: datetime) -> int:
        return _pooled_count(
            self._pool,
            "SELECT count(*) FROM login_attempts WHERE ip_hash = %s AND outcome = 'fail' AND attempted_at >= %s",
            (ip_hash, since),
        )


class PgAudits:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def add(self, row: AuditRecord) -> None:
        self._conn.execute(
            """
            INSERT INTO audit_events (
                occurred_at, request_id, actor_user_id, actor_role, action,
                target_kind, target_id, reason_code, outcome, detail_json
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, '{}'::jsonb)
            """,
            (
                row.occurred_at,
                row.request_id,
                row.actor_user_id or None,
                row.actor_role or None,
                row.action,
                row.target_kind or None,
                row.target_id or None,
                row.reason_code or None,
                row.outcome,
            ),
        )

    def list_rows(
        self,
        *,
        limit: int,
        offset: int,
        action: str,
        actor_user_id: str,
        since: datetime | None,
        until: datetime | None,
        outcome: str = "",
    ) -> tuple[tuple[AuditRecord, ...], int]:
        clauses = ["TRUE"]
        params: list[object] = []
        if action:
            clauses.append("action = %s")
            params.append(action)
        if actor_user_id:
            clauses.append("actor_user_id = %s")
            params.append(actor_user_id)
        if outcome:
            clauses.append("outcome = %s")
            params.append(outcome)
        if since is not None:
            clauses.append("occurred_at >= %s")
            params.append(since)
        if until is not None:
            clauses.append("occurred_at <= %s")
            params.append(until)
        where = " AND ".join(clauses)
        bound = tuple(params)
        total = _count(self._conn, f"SELECT count(*) FROM audit_events WHERE {where}", bound)
        rows = _many(
            self._conn,
            f"""
            SELECT occurred_at, request_id,
                   COALESCE(actor_user_id, ''), COALESCE(actor_role, ''), action,
                   COALESCE(target_kind, ''), COALESCE(target_id, ''),
                   COALESCE(reason_code, ''), outcome, COALESCE(detail_json::text, '')
            FROM audit_events
            WHERE {where}
            ORDER BY occurred_at DESC, event_id DESC
            LIMIT %s OFFSET %s
            """,
            (*bound, limit, offset),
            _audit,
        )
        return rows, total


class PgDb:
    def __init__(self, conn: Any, pool: Any) -> None:
        from backend.identity.adapters.pg_enrollment import PgAcademic, PgEvents, PgSubjects

        from backend.identity.adapters.pg_links import PgLinks

        self.users = PgUsers(conn)
        self.students = PgStudents(conn)
        self.links = PgLinks(conn)
        self.grants = PgGrants(conn)
        self.sessions = PgSessions(conn)
        self.attempts = PgAttempts(pool)
        self.audits = PgAudits(conn)
        self.academic = PgAcademic(conn)
        self.subjects = PgSubjects(conn)
        self.events = PgEvents(conn)
        self.conn = conn

    def external_id_lock(self) -> None:
        """Held until this transaction ends, so two people adding students never pick the same number."""
        self.conn.execute("SELECT pg_advisory_xact_lock(hashtext('k12.student.external_id'))")

    @contextmanager
    def student_create_lock(self, created_by: str, operation_key: str) -> Iterator[None]:
        self.conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
            ("k12.student.create", created_by + "\n" + operation_key),
        )
        yield

    def read_student_create(self, created_by: str, operation_key: str) -> tuple[str, str] | None:
        row = self.conn.execute(
            """
            SELECT intent_digest, student_id
            FROM student_create_key
            WHERE created_by = %s AND operation_key = %s
            """,
            (created_by, operation_key),
        ).fetchone()
        if row is None:
            return None
        return str(row[0]), str(row[1])

    def save_student_create(self, created_by: str, operation_key: str, intent_digest: str, student_id: str) -> None:
        self.conn.execute(
            """
            INSERT INTO student_create_key (created_by, operation_key, intent_digest, student_id, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (created_by, operation_key, intent_digest, student_id),
        )

    @contextmanager
    def roster_import_lock(self, created_by: str, operation_key: str) -> Iterator[None]:
        self.conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
            ("k12.roster.import", created_by + "\n" + operation_key),
        )
        yield

    def read_roster_import(self, created_by: str, operation_key: str) -> tuple[str, str] | None:
        row = self.conn.execute(
            """
            SELECT preview_token, summary_json
            FROM roster_import_apply
            WHERE created_by = %s AND operation_key = %s
            """,
            (created_by, operation_key),
        ).fetchone()
        if row is None:
            return None
        return str(row[0]), str(row[1])

    def save_roster_import(self, created_by: str, operation_key: str, preview_token: str, summary_json: str) -> None:
        self.conn.execute(
            """
            INSERT INTO roster_import_apply (created_by, operation_key, preview_token, summary_json, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (created_by, operation_key, preview_token, summary_json),
        )


def _write(conn: Any, statement: str, params: tuple[object, ...]) -> None:
    try:
        conn.execute(statement, params)
    except UniqueViolation as exc:
        name = exc.diag.constraint_name or ""
        if "username" in name:
            raise Conflict("username_taken") from exc
        if name == "teacher_grants_one_active":
            raise Conflict("already_granted") from exc
        if name == "students_external_id_key":
            raise Conflict("external_id_taken") from exc
        raise


def _one(conn: Any, statement: str, params: tuple[object, ...], build: Any) -> Any:
    row = conn.execute(statement, params).fetchone()
    if row is None:
        return None
    return build(row)


def _many(conn: Any, statement: str, params: tuple[object, ...], build: Any) -> tuple[Any, ...]:
    return tuple(build(row) for row in conn.execute(statement, params).fetchall())


def _count(conn: Any, statement: str, params: tuple[object, ...]) -> int:
    row = conn.execute(statement, params).fetchone()
    return int(row[0])


def _pooled(pool: Any, statement: str, params: tuple[object, ...]) -> None:
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute(statement, params)


def _pooled_count(pool: Any, statement: str, params: tuple[object, ...]) -> int:
    with pool.connection() as conn:
        with conn.transaction():
            return _count(conn, statement, params)


def _user(row: tuple[object, ...]) -> User:
    return User(
        user_id=str(row[0]),
        username=str(row[1]),
        role=str(row[2]),
        status=str(row[3]),
        password_hash=str(row[4]),
        password_algo=str(row[5]),
        created_at=row[6],  # type: ignore[arg-type]
        updated_at=row[7],  # type: ignore[arg-type]
        disabled_at=row[8],  # type: ignore[arg-type]
        must_change_password=bool(row[9]),
        student_roster_scope=str(row[10] or "none"),
        can_view_all_subjects=bool(row[11]),
    )


def _student_params(student: Student) -> tuple[object, ...]:
    return (
        student.student_id,
        student.external_id,
        student.name or None,
        student.grade,
        student.subject_id,
        student.status,
        student.created_by,
        student.created_at,
        student.updated_at,
        student.class_name or "",
        student.entry_grade_code,
        student.entry_academic_year,
        student.enrolled_on,
        int(student.grade_offset or 0),
        bool(student.auto_promote),
    )


def _student(row: tuple[object, ...]) -> Student:
    name = row[2]
    return Student(
        student_id=str(row[0]),
        external_id=str(row[1]),
        name="" if name is None else str(name),
        grade=str(row[3]),
        subject_id=str(row[4]),
        status=str(row[5]),
        created_by=str(row[6]),
        created_at=row[7],  # type: ignore[arg-type]
        updated_at=row[8],  # type: ignore[arg-type]
        class_name="" if row[9] is None else str(row[9]),
        entry_grade_code=None if row[10] is None else int(row[10]),  # type: ignore[arg-type]
        entry_academic_year=None if row[11] is None else int(row[11]),  # type: ignore[arg-type]
        enrolled_on=row[12],  # type: ignore[arg-type]
        grade_offset=int(row[13] or 0),
        auto_promote=bool(row[14]),
    )


def _grant(row: tuple[object, ...]) -> Grant:
    return Grant(
        grant_id=str(row[0]),
        teacher_id=str(row[1]),
        student_id=str(row[2]),
        subject_id=str(row[3]),
        granted_by=str(row[4]),
        granted_at=row[5],  # type: ignore[arg-type]
        revoked_at=row[6],  # type: ignore[arg-type]
    )


def _session(row: tuple[object, ...]) -> Session:
    return Session(
        session_id=str(row[0]),
        user_id=str(row[1]),
        csrf_token=str(row[2]),
        issued_at=row[3],  # type: ignore[arg-type]
        last_seen_at=row[4],  # type: ignore[arg-type]
        expires_at=row[5],  # type: ignore[arg-type]
        revoked_at=row[6],  # type: ignore[arg-type]
        user_agent_hash=str(row[7]),
        ip_hash=str(row[8]),
    )


def _audit(row: tuple[object, ...]) -> AuditRecord:
    return AuditRecord(
        occurred_at=row[0],  # type: ignore[arg-type]
        request_id=str(row[1]),
        actor_user_id=str(row[2]),
        actor_role=str(row[3]),
        action=str(row[4]),
        target_kind=str(row[5]),
        target_id=str(row[6]),
        reason_code=str(row[7]),
        outcome=str(row[8]),
        detail_json=str(row[9]) if len(row) > 9 else "",
    )
