"""Open PostgreSQL when K12_PG_DSN is set. A failure exits without printing the DSN."""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, ContextManager, Iterator

from backend.bootstrap.compose import FanLog, Loop, _loop, _runtime_sinks, make_deps
from backend.bootstrap.error_ring import ErrorRing
from backend.bootstrap.run_mode import require_file_dir
from backend.bootstrap.stdout_log import StdoutLogger
from backend.identity.adapters.authorizer import GrantAuthorizer, PoolGrantReader
from backend.kernel.logger import CompositeLogger
from backend.kernel.use_log import emit


_WAIT_SECONDS = 5


def open_postgres() -> Loop:
    require_file_dir(
        os.environ.get("K12_ENV", ""),
        os.environ.get("K12_FILE_DIR", ""),
        StdoutLogger(),
    )
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    pool = _pool_or_exit(dsn)
    runtime = _runtime_sinks()
    errors = ErrorRing()
    directory = Path(os.environ.get("K12_LOG_DIR", "./var/log/k12"))
    from backend.bootstrap.audit_pg import AuditPg

    audit = AuditPg(pool, FanLog(runtime), directory / "audit-fallback.jsonl")
    logger = CompositeLogger(runtime, audit, errors)
    from backend.identity.adapters.pg_store import PgAttempts

    attempts = PgAttempts(pool)
    deps = make_deps(attempts, logger)
    approvals, practice, files, items, intake = _catalog_stores(pool)
    points, tagger, bank = _knowledge(pool, approvals)
    from backend.ai.adapters.pg_runs import PgRuns
    from backend.practice.adapters.pg_decision import PgDecisions
    from backend.practice.adapters.pg_layout import PgLayoutOverrides
    from backend.practice.adapters.pg_templates import PgLayoutTemplates
    from backend.catalog.adapters.pg_answers import PgAnswers
    from backend.catalog.adapters.pg_books import PgBooks
    from backend.catalog.adapters.pg_publications import PgPublications
    from backend.catalog.adapters.pg_questions import PgQuestions
    from backend.identity.adapters.pg_branding import PgBranding

    return _loop(
        auth=GrantAuthorizer(PoolGrantReader(pool)),  # type: ignore[arg-type]
        logger=logger,
        errors=errors,
        identity=pool,
        deps=deps,
        opener=scoped_opener(pool),
        approvals=approvals,
        practice=practice,
        files=files,
        questions=PgQuestions(pool),
        answers=PgAnswers(pool),
        publications=PgPublications(pool),
        items=items,
        composed=items,
        intake=intake,
        ai_runs=PgRuns(pool),
        decisions=PgDecisions(pool),
        books=PgBooks(pool),
        layouts=PgLayoutOverrides(pool),
        templates=PgLayoutTemplates(pool),
        branding=PgBranding(pool),
        reports=_reports(pool),
        parent_shares=_parent_shares(pool),
        ai_slots=_slots(pool),
        knowledge_points=points,
        knowledge_tagger=tagger,
        knowledge_bank=bank,
        issue_batches=_issue_batches(pool),
        mistakes=_mistakes(pool),
        mastery=_mastery(pool),
        editions=_editions(pool),
        teaching=_teaching(pool),
        student_portal=_student_portal(pool),
    )


def _knowledge(pool: object, approvals: object) -> tuple[object, object, object]:
    from backend.catalog.application.approved_question import ApprovedQuestionReader
    from backend.knowledge.models import ApprovedQuestion
    from backend.knowledge.pg import PgKnowledgePoints, PgMethods, PgQuestionTagger
    from backend.knowledge.pg_bank import PgKnowledgeBank

    class _View:
        def __init__(self, reader: ApprovedQuestionReader) -> None:
            self._reader = reader

        def approved(self, question_version_id: str) -> ApprovedQuestion | None:
            snapshot = self._reader.approved(question_version_id)
            if snapshot is None:
                return None
            order = getattr(snapshot, "item_order", ()) or ()
            structure = "composite" if len(order) > 1 else "single"
            return ApprovedQuestion(snapshot.question_version_id, snapshot.subject_id, structure)

    points = PgKnowledgePoints(pool)
    methods = PgMethods(pool)
    tagger = PgQuestionTagger(pool, points, methods, _View(ApprovedQuestionReader(approvals)))  # type: ignore[arg-type]
    bank = PgKnowledgeBank(pool, points, methods, tagger)
    return points, tagger, bank


def _mastery(pool: object) -> object:
    from backend.practice.adapters.pg_mastery import PgMastery

    return PgMastery(pool)


def _editions(pool: object) -> object:
    from backend.practice.adapters.pg_editions import PgEditions

    return PgEditions(pool)


def _student_portal(pool: object) -> object:
    from backend.practice.adapters.pg_portal import PgStudentPortal

    return PgStudentPortal(pool)


def _teaching(pool: object) -> object:
    from backend.practice.adapters.pg_teaching import PgTeaching

    return PgTeaching(pool)


def _mistakes(pool: object) -> object:
    from backend.practice.adapters.pg_mistakes import PgMistakes

    return PgMistakes(pool)


def _issue_batches(pool: object) -> object:
    from backend.practice.adapters.pg_issue_batch import PgIssueBatches

    return PgIssueBatches(pool)


def _slots(pool: object) -> object:
    from backend.ai.adapters.pg_slots import PgAiSlotConfigs

    return PgAiSlotConfigs(pool)


def _reports(pool: object) -> object:
    from backend.practice.adapters.pg_reports import PgReports

    return PgReports(pool)


def _parent_shares(pool: object) -> object:
    from backend.practice.adapters.pg_parent_shares import PgParentShares

    return PgParentShares(pool)


def _catalog_stores(pool: object) -> tuple[object, object, object, object, object]:
    """DSN path stores approvals and papers in PostgreSQL. Empty K12_FILE_DIR keeps bytes in memory."""
    from backend.catalog.adapters.pg_approvals import PgApprovals
    from backend.practice.adapters.files import MemoryFiles
    from backend.practice.adapters.pg_files import PgFiles
    from backend.practice.adapters.pg_intake import PgIntake
    from backend.practice.adapters.pg_items import PgPracticeItems
    from backend.practice.adapters.pg_practice import PgPractice

    directory = os.environ.get("K12_FILE_DIR", "").strip()
    if directory:
        files: object = PgFiles(pool, Path(directory))
    else:
        emit(
            StdoutLogger(),
            level="WARN",
            event="startup_degraded",
            request_id="boot",
            module="bootstrap",
            outcome="memory_files",
            started=time.perf_counter(),
        )
        files = MemoryFiles()
    return PgApprovals(pool), PgPractice(pool), files, PgPracticeItems(pool), PgIntake(pool)


def scoped_opener(pool: object) -> Callable[[], ContextManager[object]]:
    """A use case holds one connection while a store borrows a second one.

    If use cases could take every connection, each would wait for one that never comes back.
    One connection therefore always stays free for the stores.
    """
    gate = threading.BoundedSemaphore(max(1, int(pool.max_size) - 1))  # type: ignore[attr-defined]
    return lambda: _scope(pool, gate)


@contextmanager
def _scope(pool: object, gate: threading.BoundedSemaphore) -> Iterator[object]:
    from backend.identity.adapters.pg_store import PgDb

    if not gate.acquire(timeout=_WAIT_SECONDS):
        raise TimeoutError("no database slot")
    try:
        with pool.connection() as conn:  # type: ignore[attr-defined]
            with conn.transaction():
                yield PgDb(conn, pool)
    finally:
        gate.release()


def _pool_or_exit(dsn: str) -> object:
    started = time.perf_counter()
    try:
        return _open_pool(dsn)
    except Exception:
        emit(
            StdoutLogger(),
            level="ERROR",
            event="use_case_failed",
            request_id="boot",
            module="bootstrap",
            outcome="store_failed",
            started=started,
        )
        raise SystemExit(1) from None


def _open_pool(dsn: str) -> object:
    import psycopg
    from psycopg_pool import ConnectionPool

    from backend.bootstrap.compose import repo_root
    from backend.bootstrap.migrate import migrate

    with psycopg.connect(dsn, connect_timeout=3, autocommit=True):
        pass
    migrate(dsn, repo_root(), "up")
    return ConnectionPool(
        dsn,
        min_size=_size("K12_PG_POOL_MIN", 1),
        max_size=max(2, _size("K12_PG_POOL_MAX", 10)),
        timeout=_WAIT_SECONDS,
        open=True,
        kwargs={"connect_timeout": 3},
    )


def _size(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    if value < 1:
        return default
    return value
