"""2.0 steps for the trial-pack drill. Synthetic rows only. No live model call.

The caller passes the already-open production server. This module never opens
database k12, k12_trial, or any name other than the two drill databases.
Slot URLs are stored and resolved in-process. Nothing here probes them.
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
from urllib.parse import urlencode
from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.identity.application.roster_sheet import _xlsx

_SCHOOL = "synth-r11-school"
_OWN = "synth-r11-own"
_PLAIN = "synth-r11-plain"
_TEACHER = "synth-r11-teacher"
_ALLOWED = frozenset({"k12_r11_src", "k12_r11_dst"})
_EXTERNAL = re.compile(r"^202407\d{3}$")
_STORED_URL = "https://8.8.8.8/v1"


def _jpeg() -> bytes:
    """Page image with its own checksum. The pack drill already stored the shared sample."""
    payload = b"synth-r11-batch"
    length = len(payload) + 2
    segment = bytes((0xFF, 0xE0, (length >> 8) & 0xFF, length & 0xFF)) + payload
    return b"\xff\xd8" + segment + bytes((0xFF, 0xDA, 0x00, 0x02)) + b"batch" + b"\xff\xd9"


def _fail(phase: str, code: str) -> None:
    """Raise the DrillFail class the running entrypoint actually catches."""
    import sys

    host = sys.modules.get("__main__")
    cls = getattr(host, "DrillFail", None) if host is not None else None
    if cls is None:
        from scripts.drill_trial_pack import DrillFail as cls
    raise cls(phase, code)


def run_phase_v2(
    *,
    admin: Any,
    teacher: Any,
    src_dsn: str,
    secrets: Any,
    student_id: str,
    teacher_id: str,
    question_ids: list[str],
    paper_id: str,
    restart: Callable[[str], None],
) -> None:
    """Brand, calendar, slots, roster, batch, knowledge, and the report."""

    _brand_and_calendar(admin)
    config_key, primary, owned = _refuse_then_save_slots(admin, secrets, restart)
    _resolve_slots(src_dsn, config_key, primary, owned)
    school, own, plain = _teachers(admin, secrets)
    imported = _roster(admin, school, own, plain, secrets)
    batch_id, batch_paper, frozen = _batch(teacher, student_id, imported, question_ids)
    _analytics(teacher, batch_id)
    _deny_other_subject(teacher, student_id, question_ids[0])
    _handover_archive(admin, school, own)
    _knowledge_and_revise(teacher, src_dsn, question_ids[0], paper_id)
    _reports(admin, teacher, src_dsn, student_id)
    _paper_unchanged(teacher, batch_paper, frozen)
    _ = teacher_id


def v2_fingerprint(dsn: str) -> tuple[tuple[tuple[object, ...], ...], ...]:
    """Row image of the 2.0 tables. Refuses every database except the drill pair."""
    from scripts.trial_bundle import split_dsn

    try:
        name = split_dsn(dsn)["name"]
    except RuntimeError as exc:
        _fail("5", "fingerprint_target")
    if name not in _ALLOWED:
        _fail("5", "fingerprint_target")
    statements = (
        "SELECT version FROM schema_migrations ORDER BY version",
        """
        SELECT student_id, subject_id, term_key, teacher_rating, strengths, weaknesses, suggestions
        FROM student_report_reviews ORDER BY student_id, subject_id, term_key
        """,
        """
        SELECT event_id, student_id, event_type, grade_label, class_name, grade_offset
        FROM student_enrollment_events ORDER BY event_id
        """,
        """
        SELECT point_id, subject_id, name, grade_band, parent_id, prerequisite_ids, chapter_name
        FROM knowledge_points ORDER BY point_id
        """,
        """
        SELECT question_version_id, point_id, role
        FROM question_knowledge_tags ORDER BY question_version_id, point_id
        """,
        "SELECT method_id, subject_id, display_name FROM knowledge_methods ORDER BY method_id",
        """
        SELECT question_version_id, method_id
        FROM question_method_tags ORDER BY question_version_id, method_id
        """,
        """
        SELECT slot_key, enabled, provider, base_url, model_name, key_mode, api_key_hint,
               octet_length(api_key_ciphertext), api_key_ciphertext, api_key_nonce
        FROM ai_slot_configs ORDER BY slot_key
        """,
    )
    found = _query(dsn, "SELECT current_database()")
    if not found or str(found[0][0]) != name:
        _fail("5", "fingerprint_target")
    return _image(dsn, statements)


def _image(dsn: str, statements: tuple[str, ...]) -> tuple[tuple[tuple[object, ...], ...], ...]:
    images = []
    for statement in statements:
        images.append(tuple(tuple(_cell(item) for item in row) for row in _rows(dsn, statement)))
    return tuple(images)


def _rows(dsn: str, statement: str) -> list[tuple[object, ...]]:
    return _query(dsn, statement)


def _query(dsn: str, statement: str, params: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    import psycopg

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        return list(conn.execute(statement, params).fetchall())


def _cell(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, memoryview):
        return bytes(value).hex()
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, list):
        return tuple(_cell(item) for item in value)
    return value


def _brand_and_calendar(admin: Any) -> None:

    status, brand = admin.request(
        "PUT",
        "/api/admin/branding",
        {"org_name": "SynthOrg", "org_slogan": "SynthSlogan"},
        expect=200,
    )
    if status != 200 or not isinstance(brand, dict) or brand.get("org_name") != "SynthOrg":
        _fail("3", "brand")
    public_status, public = admin.request("GET", "/api/branding", expect=200)
    if public_status != 200 or not isinstance(public, dict) or public.get("org_name") != "SynthOrg":
        _fail("3", "brand_public")
    status, academic = admin.request(
        "PUT",
        "/api/admin/institution/academic",
        {
            "enabled_subjects": ["math", "chinese", "english"],
            "max_grade_code": 9,
            "term_overrides": {"2026-spring": "2026-02-04"},
        },
        expect=200,
    )
    enabled = academic.get("enabled_subjects") if isinstance(academic, dict) else None
    codes = {row.get("id") for row in enabled} if isinstance(enabled, list) else set()
    if (
        status != 200
        or not isinstance(academic, dict)
        or academic.get("max_grade_code") != 9
        or academic.get("spring_overridden") is not True
        or "math" not in codes
    ):
        _fail("3", "academic")


def _refuse_then_save_slots(admin: Any, vault: Any, restart: Callable[[str], None]) -> tuple[str, str, str]:

    planted = vault.add("Aa1" + secrets.token_hex(8))
    status, body = admin.request(
        "PUT",
        "/api/admin/ai/slots/vision_grading",
        _slot_body("independent", planted),
    )
    code = body.get("code") if isinstance(body, dict) else ""
    encoded = json.dumps(body, ensure_ascii=True) if isinstance(body, dict) else ""
    if status != 409 or code != "config_key_missing" or planted in encoded:
        _fail("3", "config_key_missing")
    listed, slots = admin.request("GET", "/api/admin/ai/slots", expect=200)
    if listed != 200 or not isinstance(slots, dict) or slots.get("key_encryption_ready") is not False:
        _fail("3", "slots_before_key")
    if planted in json.dumps(slots, ensure_ascii=True):
        _fail("3", "slot_echo")
    config_key = vault.add(base64.b64encode(secrets.token_bytes(32)).decode("ascii"))
    restart(config_key)
    probed, probe = admin.request("POST", "/api/admin/ai/slots/vision_grading/test", {})
    if probed != 200 or not isinstance(probe, dict) or probe.get("status") != "unconfigured" or probe.get("ok") is not False:
        _fail("3", "slot_unconfigured")
    primary = vault.add("Aa1" + secrets.token_hex(8))
    owned = vault.add("Aa1" + secrets.token_hex(8))
    saved_keys = {
        "vision_grading": (primary, "independent"),
        "text_analysis": ("", "inherit_primary"),
        "question_import": (owned, "independent"),
        "tutor_chat": ("", "inherit_primary"),
    }
    for slot_key, (secret, mode) in saved_keys.items():
        saved_status, saved = admin.request("PUT", f"/api/admin/ai/slots/{slot_key}", _slot_body(mode, secret), expect=200)
        dumped = json.dumps(saved, ensure_ascii=True) if isinstance(saved, dict) else ""
        if saved_status != 200 or primary in dumped or owned in dumped or planted in dumped:
            _fail("3", "slot_save")
    ready_status, ready = admin.request("GET", "/api/admin/ai/slots", expect=200)
    dumped = json.dumps(ready, ensure_ascii=True) if isinstance(ready, dict) else ""
    if ready_status != 200 or not isinstance(ready, dict) or ready.get("key_encryption_ready") is not True:
        _fail("3", "slots_ready")
    if primary in dumped or owned in dumped:
        _fail("3", "slot_echo")
    return config_key, primary, owned


def _slot_body(mode: str, secret: str) -> dict[str, object]:
    return {
        "provider": "openai_compatible",
        "base_url": _STORED_URL,
        "model_name": "synth-drill",
        "enabled": True,
        "key_mode": mode,
        "api_key": secret,
        "timeout_sec": 30,
    }


def _resolve_slots(dsn: str, config_key: str, primary: str, owned: str) -> None:
    from backend.ai.adapters.config_cipher import AesSlotCipher
    from backend.ai.adapters.pg_slots import PgAiSlotConfigs
    from backend.ai.application.slots import resolve

    os.environ["K12_CONFIG_KEY"] = config_key

    class _Pool:
        def connection(self) -> Any:
            import psycopg

            return psycopg.connect(dsn)

    store = PgAiSlotConfigs(_Pool())
    cipher = AesSlotCipher()
    vision = resolve(store, cipher, "vision_grading")
    text = resolve(store, cipher, "text_analysis")
    question = resolve(store, cipher, "question_import")
    tutor = resolve(store, cipher, "tutor_chat")
    if vision is None or text is None or question is None or tutor is None:
        _fail("3", "slot_resolve")
    if vision.api_key != primary or text.api_key != primary or tutor.api_key != primary:
        _fail("3", "slot_inherit")
    if question.api_key != owned or owned == primary:
        _fail("3", "slot_independent")


def _teachers(admin: Any, vault: Any) -> tuple[Any, Any, Any]:
    from scripts.drill_trial_pack import Http

    made = {}
    for username, scope in ((_SCHOOL, "school"), (_OWN, "own"), (_PLAIN, "none")):
        secret = vault.add("Aa1" + secrets.token_hex(8))
        status, body = admin.request(
            "POST",
            "/api/admin/teachers",
            {"username": username, "secret": secret},
            expect=200,
        )
        if status != 200 or not isinstance(body, dict) or not body.get("user_id"):
            _fail("3", "teacher_create")
        user_id = str(body["user_id"])
        saved, card = admin.request(
            "PUT",
            f"/api/admin/teachers/{user_id}/permissions",
            {"student_roster_scope": scope, "can_view_all_subjects": False},
            expect=200,
        )
        if saved != 200 or not isinstance(card, dict) or card.get("student_roster_scope") != scope:
            _fail("3", "teacher_scope")
        client = Http(admin.base, vault)
        client.phase = "3"
        client.login(username, secret)
        made[username] = client
    school = made[_SCHOOL]
    refused, denied = school.request("GET", "/api/admin/ai/slots")
    if refused != 403 or not isinstance(denied, dict) or denied.get("code") != "permission_denied":
        _fail("3", "school_slots")
    brand_status, brand_body = school.request("PUT", "/api/admin/branding", {"org_name": "Nope", "org_slogan": "Nope"})
    if brand_status != 403 or not isinstance(brand_body, dict) or brand_body.get("code") != "permission_denied":
        _fail("3", "school_brand")
    audit_status, audit_body = school.request("GET", "/api/admin/audit")
    if audit_status != 403 or not isinstance(audit_body, dict) or audit_body.get("code") != "permission_denied":
        _fail("3", "school_audit")
    return school, made[_OWN], made[_PLAIN]


def _roster(admin: Any, school: Any, own: Any, plain: Any, vault: Any) -> str:

    _ = admin, vault
    blob = _xlsx((("", "SynthJia", "七年级", "1班", "2024-09-01", "数学", _TEACHER),))
    own_status, own_body = own.request(
        "POST",
        "/api/students/import?dry_run=1",
        raw=blob,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        extra_headers={"x-filename": "roster.xlsx"},
    )
    if own_status != 403 or not isinstance(own_body, dict) or own_body.get("code") != "permission_denied":
        _fail("3", "own_import")
    plain_status, plain_body = plain.request(
        "POST",
        "/api/students",
        {"name": "SynthNo", "grade_code": 7, "subject_ids": ["math"], "enrolled_on": "2024-09-01"},
    )
    if plain_status != 403 or not isinstance(plain_body, dict) or plain_body.get("code") != "permission_denied":
        _fail("3", "plain_create")
    preview_status, preview = _upload(school, blob, dry_run=True)
    if (
        preview_status != 200
        or not isinstance(preview, dict)
        or preview.get("applied") is not False
        or preview.get("total_rows") != 1
        or preview.get("errors")
    ):
        _fail("3", "roster_preview")
    applied_status, applied = _upload(school, blob, dry_run=False, binding=preview if isinstance(preview, dict) else None)
    if applied_status != 200 or not isinstance(applied, dict) or applied.get("applied") is not True or applied.get("created") != 1:
        _fail("3", "roster_import")
    return _imported_id(school)


def _imported_id(school: Any) -> str:
    """The import response keeps the blank 学号. Read the allocated id from the roster list."""

    status, body = school.request("GET", "/api/students?status=active", expect=200)
    rows = body.get("students") if isinstance(body, dict) else None
    if status != 200 or not isinstance(rows, list):
        _fail("3", "roster_list")
    matched = [row for row in rows if isinstance(row, dict) and row.get("name") == "SynthJia"]
    if len(matched) != 1 or not _EXTERNAL.fullmatch(str(matched[0].get("external_id") or "")):
        _fail("3", "auto_external_id")
    return str(matched[0]["student_id"])


def _upload(client: Any, blob: bytes, *, dry_run: bool, binding: dict[str, object] | None = None) -> tuple[int, object]:
    query = {"dry_run": "1" if dry_run else "0"}
    if binding:
        query["preview_token"] = str(binding.get("preview_token") or "")
        query["expected_file_sha256"] = str(binding.get("file_sha256") or "")
        query["expected_plan_digest"] = str(binding.get("plan_digest") or "")
        query["expected_roster_revision"] = str(binding.get("roster_revision") or "")
    return client.request(
        "POST",
        "/api/students/import?" + urlencode(query),
        raw=blob,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        extra_headers={"x-filename": "roster.xlsx"},
    )


def _batch(teacher: Any, student_id: str, imported_id: str, question_ids: list[str]) -> tuple[str, str, dict[str, str]]:

    status, body = teacher.request(
        "POST",
        "/api/practice/papers/batch",
        {
            "student_ids": [student_id, imported_id],
            "subject_id": "math",
            "review_version_id": "rev-synth-r11-batch",
            "items": [{"question_version_id": question_ids[0]}],
            "paper_title": "Synth Batch Title",
        },
        expect=200,
    )
    papers = body.get("papers") if isinstance(body, dict) else None
    if status != 200 or not isinstance(papers, list) or len(papers) != 2:
        _fail("3", "batch_issue")
    batch_id = str(papers[0].get("batch_id") or "")
    if not batch_id or any(str(row.get("batch_id") or "") != batch_id or row.get("paper_title") != "Synth Batch Title" for row in papers):
        _fail("3", "batch_face")
    if any(not str(row.get("grade_snapshot") or "") or not str(row.get("term_key") or "") for row in papers):
        _fail("3", "batch_stamp")
    paper = papers[0]
    uploaded, upload = teacher.request(
        "PUT",
        f"/api/practice/papers/{paper['paper_id']}/pages/1/intake?located_by=manual",
        raw=_jpeg(),
        content_type="image/jpeg",
    )
    if uploaded != 200 or not isinstance(upload, dict) or not str(upload.get("intake_id") or "").startswith("intake-"):
        _fail("3", "batch_intake")
    decided, decision = teacher.request(
        "PUT",
        f"/api/practice/papers/{paper['paper_id']}/items/1/decision",
        {"action": "manual", "verdict": "partial"},
    )
    if decided != 200 or not isinstance(decision, dict) or decision.get("verdict") != "partial":
        _fail("3", "partial")
    frozen = {
        "paper_id": str(paper["paper_id"]),
        "paper_title": str(paper["paper_title"]),
        "batch_id": batch_id,
        "grade_snapshot": str(paper["grade_snapshot"]),
        "term_key": str(paper["term_key"]),
        "class_name_snapshot": str(paper.get("class_name_snapshot") or ""),
        "file_id": str(paper.get("file_id") or ""),
    }
    return batch_id, frozen["paper_id"], frozen


def _analytics(teacher: Any, batch_id: str) -> None:

    status, body = teacher.request("GET", "/api/practice/analytics/class?batch_id=" + batch_id, expect=200)
    selected = body.get("selected") if isinstance(body, dict) else None
    summary = body.get("summary") if isinstance(body, dict) else None
    if (
        status != 200
        or not isinstance(selected, dict)
        or selected.get("batch_id") != batch_id
        or not isinstance(summary, dict)
        or summary.get("score_note") != "完全正确率按全对题除以有效已判题，部分对不折半"
        or int(summary.get("confirmed_items") or 0) < 1
    ):
        _fail("3", "class_analytics")
    other, empty = teacher.request("GET", "/api/practice/analytics/class?batch_id=" + ("0" * 32), expect=200)
    other_summary = empty.get("summary") if isinstance(empty, dict) else None
    if other != 200 or not isinstance(other_summary, dict) or int(other_summary.get("confirmed_items") or 0) != 0:
        _fail("3", "class_analytics_filter")


def _deny_other_subject(teacher: Any, student_id: str, question_id: str) -> None:

    status, body = teacher.request("GET", f"/api/practice/students/{student_id}/report?subject_id=chinese")
    if status != 403 or not isinstance(body, dict) or body.get("code") != "permission_denied":
        _fail("3", "cross_subject")
    written, written_body = teacher.request(
        "PUT",
        f"/api/practice/students/{student_id}/report-review",
        _review("synth-denied", "2025-fall") | {"subject_id": "chinese"},
    )
    if written != 403 or not isinstance(written_body, dict) or written_body.get("code") != "permission_denied":
        _fail("3", "cross_subject_write")
    issued, issued_body = teacher.request(
        "POST",
        "/api/practice/papers",
        {
            "student_id": student_id,
            "subject_id": "chinese",
            "review_version_id": "rev-synth-r11-deny",
            "items": [{"question_version_id": question_id}],
        },
    )
    issued_code = issued_body.get("code") if isinstance(issued_body, dict) else ""
    if issued == 200 or issued_code not in {"unauthorized", "permission_denied", "subject_mismatch"}:
        _fail("3", "cross_subject_issue")


def _handover_archive(admin: Any, school: Any, own: Any) -> None:

    status, created = own.request(
        "POST",
        "/api/students",
        {
            "name": "SynthOwn",
            "class_name": "2班",
            "subject_ids": ["math"],
            "grade_code": 7,
            "enrolled_on": "2024-09-01",
        },
        expect=200,
    )
    if status != 200 or not isinstance(created, dict) or not _EXTERNAL.fullmatch(str(created.get("external_id") or "")):
        _fail("3", "own_create")
    student_id = str(created["student_id"])
    own_id = _user_id(admin, _OWN)
    school_id = _user_id(admin, _SCHOOL)
    moved, handover = school.request(
        "POST",
        "/api/admin/grants/handover",
        {
            "from_teacher_id": own_id,
            "to_teacher_id": school_id,
            "subject_id": "math",
            "student_ids": [student_id],
        },
        expect=200,
    )
    if moved != 200 or not isinstance(handover, dict) or handover.get("count") != 1:
        _fail("3", "handover")
    archived, archive_body = school.request("POST", f"/api/students/{student_id}/archive", {})
    if archived != 200 or not isinstance(archive_body, dict) or archive_body.get("status") != "archived":
        _fail("3", "archive")
    restored, restore_body = school.request("POST", f"/api/students/{student_id}/reactivate", {})
    if restored != 200 or not isinstance(restore_body, dict) or restore_body.get("status") != "active":
        _fail("3", "reactivate")


def _user_id(admin: Any, username: str) -> str:

    status, body = admin.request("GET", "/api/admin/teachers", expect=200)
    rows = body.get("teachers") if isinstance(body, dict) else body if isinstance(body, list) else None
    if status != 200:
        _fail("3", "teacher_list")
    if isinstance(body, dict):
        rows = body.get("teachers") or body.get("users")
    found = [row for row in rows or [] if isinstance(row, dict) and row.get("username") == username]
    if len(found) != 1 or not found[0].get("user_id"):
        _fail("3", "teacher_list")
    return str(found[0]["user_id"])


def _knowledge_and_revise(teacher: Any, dsn: str, question_id: str, paper_id: str) -> None:

    before_items = _query(
        dsn,
        "SELECT order_no, question_version_id FROM practice_item WHERE paper_id = %s ORDER BY order_no",
        (paper_id,),
    )
    before_file = _file_checksum(teacher, paper_id)
    for payload in (
        {
            "point_id": "synth-r11-prior",
            "subject_id": "math",
            "name": "SynthPrior",
            "grade_band": "junior",
            "parent_id": "",
            "prerequisite_ids": [],
            "chapter_name": "synth-ch",
        },
        {
            "point_id": "synth-r11-later",
            "subject_id": "math",
            "name": "SynthLater",
            "grade_band": "senior",
            "parent_id": "synth-r11-prior",
            "prerequisite_ids": ["synth-r11-prior"],
            "chapter_name": "synth-ch",
        },
    ):
        status, body = teacher.request("POST", "/api/knowledge/points", payload, expect=200)
        if status != 200 or not isinstance(body, dict) or body.get("point_id") != payload["point_id"]:
            _fail("3", "knowledge_point")
    tagged = _query(
        dsn,
        """
        SELECT pi.question_version_id
        FROM practice_item pi
        JOIN teacher_decision td ON td.paper_id = pi.paper_id AND td.order_no = pi.order_no
        WHERE pi.paper_id = %s AND td.verdict = 'incorrect' AND td.voided_at IS NULL
        """,
        (paper_id,),
    )
    if not tagged:
        _fail("3", "incorrect_version")
    _query_write(
        dsn,
        """
        INSERT INTO question_knowledge_tags (question_version_id, point_id, created_at, role)
        VALUES (%s, 'synth-r11-later', now(), 'primary')
        """,
        (str(tagged[0][0]),),
    )
    revised, created = teacher.request(
        "PUT",
        f"/api/catalog/{question_id}/revise",
        {"stem": "synth-revised-stem", "point_ids": ["synth-r11-later"]},
        expect=200,
    )
    new_id = created.get("question_version_id") if isinstance(created, dict) else ""
    if revised != 200 or not new_id or new_id == question_id:
        _fail("3", "revise_question")
    retired, retired_body = teacher.request("POST", f"/api/catalog/{new_id}/retire", {})
    if retired != 200 or not isinstance(retired_body, dict) or retired_body.get("retired") is not True:
        _fail("3", "retire_question")
    after_items = _query(
        dsn,
        "SELECT order_no, question_version_id FROM practice_item WHERE paper_id = %s ORDER BY order_no",
        (paper_id,),
    )
    if after_items != before_items or _file_checksum(teacher, paper_id) != before_file:
        _fail("3", "issued_paper_rewritten")


def _reports(admin: Any, teacher: Any, dsn: str, student_id: str) -> None:

    named, card = admin.request("PUT", f"/api/students/{student_id}", {"name": "SynthName1"}, expect=200)
    if named != 200 or not isinstance(card, dict) or card.get("name") != "SynthName1":
        _fail("3", "student_name")
    first, first_body = teacher.request(
        "PUT",
        f"/api/practice/students/{student_id}/report-review",
        _review("synth-strength-current", ""),
        expect=200,
    )
    second, second_body = teacher.request(
        "PUT",
        f"/api/practice/students/{student_id}/report-review",
        _review("synth-strength-prior", "2025-fall"),
        expect=200,
    )
    if first != 200 or second != 200 or not isinstance(first_body, dict) or not isinstance(second_body, dict):
        _fail("3", "report_review")
    current, current_body = teacher.request(
        "GET",
        f"/api/practice/students/{student_id}/report?subject_id=math&scope=term&term_key=2026-fall",
        expect=200,
    )
    prior, prior_body = teacher.request(
        "GET",
        f"/api/practice/students/{student_id}/report?subject_id=math&scope=term&term_key=2025-fall",
        expect=200,
    )
    whole, whole_body = teacher.request(
        "GET",
        f"/api/practice/students/{student_id}/report?subject_id=math&scope=all",
        expect=200,
    )
    current_review = current_body.get("review") if isinstance(current_body, dict) else None
    prior_review = prior_body.get("review") if isinstance(prior_body, dict) else None
    prerequisites = whole_body.get("prerequisites") if isinstance(whole_body, dict) else None
    if (
        current != 200
        or prior != 200
        or whole != 200
        or not isinstance(current_review, dict)
        or current_review.get("strengths") != "synth-strength-current"
        or not isinstance(prior_review, dict)
        or prior_review.get("strengths") != "synth-strength-prior"
        or not isinstance(prerequisites, list)
        or not prerequisites
    ):
        _fail("3", "report_scope")
    quiet_status, quiet = teacher.request(
        "GET",
        f"/api/practice/students/{student_id}/report.pdf?subject_id=math",
        content_type="application/pdf",
    )
    named_status, named_pdf = teacher.request(
        "GET",
        f"/api/practice/students/{student_id}/report.pdf?subject_id=math&include_name=1",
        content_type="application/pdf",
    )
    if (
        quiet_status != 200
        or named_status != 200
        or not isinstance(quiet, bytes)
        or not isinstance(named_pdf, bytes)
        or not quiet.startswith(b"%PDF-")
        or b"SynthName1" in quiet
        or b"SynthName1" not in named_pdf
    ):
        _fail("3", "report_pdf")
    details = _query(
        dsn,
        "SELECT detail_json::text FROM audit_events WHERE action = 'report_pdf_exported_with_name'",
    )
    if not details:
        _fail("3", "report_pdf_audit")
    for row in details:
        text = str(row[0])
        if "SynthName1" in text or student_id not in text or "math" not in text:
            _fail("3", "report_pdf_audit")


def _review(strengths: str, term_key: str) -> dict[str, object]:
    return {
        "subject_id": "math",
        "teacher_rating": 4,
        "ability_scores": {},
        "strengths": strengths,
        "weaknesses": "synth-weak",
        "suggestions": "synth-next",
        "term_key": term_key,
    }


def _paper_unchanged(teacher: Any, paper_id: str, frozen: dict[str, str]) -> None:

    status, body = teacher.request("GET", "/api/practice/papers", expect=200)
    papers = body.get("papers") if isinstance(body, dict) else []
    found = [row for row in papers if isinstance(row, dict) and row.get("paper_id") == paper_id]
    if status != 200 or len(found) != 1:
        _fail("3", "batch_reread")
    row = found[0]
    for key in ("paper_title", "batch_id", "grade_snapshot", "term_key", "class_name_snapshot", "file_id"):
        if str(row.get(key) or "") != frozen[key]:
            _fail("3", "batch_frozen")


def _file_checksum(teacher: Any, paper_id: str) -> str:

    status, body = teacher.request("GET", "/api/practice/papers", expect=200)
    papers = body.get("papers") if isinstance(body, dict) else []
    for row in papers if isinstance(papers, list) else []:
        if isinstance(row, dict) and row.get("paper_id") == paper_id:
            return str(row.get("file_checksum") or "")
    _fail("3", "file_checksum")


def _query_write(dsn: str, statement: str, params: tuple[object, ...]) -> None:
    import psycopg

    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute(statement, params)
        conn.commit()
