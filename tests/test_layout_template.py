"""Named paper templates. Stems are synthetic. PostgreSQL runs only when K12_PG_DSN is set."""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.domain.publication import Publication
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.kernel.result import Err, Ok
from backend.practice.adapters.memory_templates import MemoryLayoutTemplates
from backend.practice.application.layout_templates import (
    effective_layout,
    list_templates,
    remove_template,
    update_template,
)
from backend.practice.domain.flow_layout import chrome_of, content_size
from backend.practice.domain.layout_params import bundled_layout_path, load_layout, parse_layout
from backend.practice.domain.layout_template import (
    BUILTIN_ID,
    PaperLayoutTemplate,
    validate_template,
)

_STEM = "synth-l3-stem"
_ANSWER = "synth-l3-answer"
_SUBJECT = "math"
_VERSION = "qv-synth-l3"


def _raw(**overrides: object) -> dict[str, object]:
    raw = json.loads(bundled_layout_path().read_text(encoding="utf-8"))
    raw.update(overrides)
    return raw


class ValidateTemplateTest(unittest.TestCase):
    def test_bundled_file_and_optional_qr_origin_stay_compatible(self) -> None:
        raw = _raw()
        checked = validate_template("系统默认 A4", raw)
        self.assertIsInstance(checked, Ok)
        params = load_layout()
        self.assertFalse(hasattr(params, "field"))
        self.assertIsNone(params.qr_x)
        self.assertIsNone(params.qr_y)
        code = 29 * params.qr_module
        quiet = params.qr_quiet_modules * params.qr_module
        chrome = chrome_of(params)
        self.assertEqual(chrome["qr"]["x"], params.page_width - params.margin_right - quiet - code)
        self.assertEqual(chrome["qr"]["y"], params.page_height - params.margin_top - quiet - code)
        both_null = parse_layout(_raw(qr_x=None, qr_y=None))
        self.assertFalse(hasattr(both_null, "field"))
        self.assertIsNone(both_null.qr_x)
        low = parse_layout(_raw(qr_x=200, qr_y=300))
        self.assertEqual(chrome_of(low)["qr"]["x"], 200)
        self.assertEqual(chrome_of(low)["qr"]["y"], 300)
        header_clear = params.header_y - params.header_font_size - 6
        self.assertAlmostEqual(content_size(low)[1], header_clear - params.margin_bottom)
        self.assertLess(content_size(params)[1], content_size(low)[1])
        high = parse_layout(_raw(qr_x=200, qr_y=700))
        block_bottom = 700 - high.qr_quiet_modules * high.qr_module
        self.assertAlmostEqual(content_size(high)[1], block_bottom - 8 - params.margin_bottom)
        self.assertLess(content_size(high)[1], content_size(params)[1])

    def test_floors_margins_and_collisions_name_the_failure(self) -> None:
        cases = {
            "qr_module": (1.6, "qr_module 小于下限 1.7"),
            "qr_quiet_modules": (3, "qr_quiet_modules 小于下限 4"),
            "mark_size": (11, "mark_size 小于下限 12"),
            "letter_width": (27, "letter_width 小于下限 28"),
            "letter_height": (19, "letter_height 小于下限 20"),
            "header_font_size": (8, "header_font_size 小于下限 9"),
            "blank_width": (35, "blank_width 小于下限 36"),
            "blank_height": (19, "blank_height 小于下限 20"),
            "mark_inset": (15, "mark_inset 小于下限 16"),
            "margin_left": (23, "margin_left 小于下限 24"),
            "margin_right": (23, "margin_right 小于下限 24"),
            "margin_top": (23, "margin_top 小于下限 24"),
            "margin_bottom": (23, "margin_bottom 小于下限 24"),
            "page_width": (295, "content_width 小于下限 200"),
            "large_height": (700, "content_height 放不下一道大解答题"),
            "header_x": (20, "页眉与定位块重叠"),
            "header_x_qr": (400, "页眉与二维码重叠"),
        }
        seen = dict(cases)
        seen.pop("header_x_qr")
        for field, (value, message) in seen.items():
            failed = validate_template("合成模板", _raw(**{field: value}))
            self.assertIsInstance(failed, Err, field)
            self.assertEqual(failed.code, "validation_failed")
            self.assertEqual(failed.message, message)
        overlap = validate_template("合成模板", _raw(header_x=400))
        self.assertEqual(overlap.message, "页眉与二维码重叠")
        outside = validate_template("合成模板", _raw(qr_x=0, qr_y=400))
        self.assertEqual(outside.message, "二维码超出页面安全区")
        # Quiet block sits on the top-left mark while staying inside the 16 pt safe area.
        on_mark = validate_template("合成模板", _raw(qr_x=30, qr_y=760))
        self.assertEqual(on_mark.message, "二维码与定位块重叠")
        self.assertEqual(validate_template("   ", _raw()).message, "name 长度必须在 1 到 64")
        self.assertEqual(validate_template("名" * 65, _raw()).message, "name 长度必须在 1 到 64")
        unknown = validate_template("合成模板", _raw(extra=1))
        self.assertEqual(unknown.message, "extra 不能识别")
        self.assertEqual(validate_template("合成模板", _raw(qr_x=True, qr_y=10)).message, "qr_x 不是数字")
        self.assertEqual(validate_template("合成模板", _raw(qr_x=float("nan"), qr_y=10)).message, "qr_x 不是有限数字")
        self.assertEqual(validate_template("合成模板", _raw(qr_x=float("inf"), qr_y=10)).message, "qr_x 不是有限数字")
        self.assertEqual(validate_template("合成模板", _raw(qr_x=20)).message, "qr_x 与 qr_y 必须同时给出")
        self.assertEqual(validate_template("合成模板", []).message, "params 必须是对象")

    def test_lower_half_qr_must_not_cover_the_body(self) -> None:
        failed = validate_template("合成模板", _raw(qr_x=200, qr_y=120))
        self.assertIsInstance(failed, Err)
        self.assertEqual(failed.code, "validation_failed")
        self.assertEqual(failed.message, "二维码与正文区重叠")


class MemoryTemplateTest(unittest.TestCase):
    def test_one_default_and_builtin_fallback(self) -> None:
        params = validate_template("甲", _raw(header_x=72)).value
        other = validate_template("乙", _raw(header_x=96)).value
        store = MemoryLayoutTemplates()
        listed = list_templates(store)
        self.assertIsInstance(listed, Ok)
        self.assertEqual(listed.value[0]["template_id"], BUILTIN_ID)
        self.assertTrue(listed.value[0]["is_default"])
        store.save(PaperLayoutTemplate("tpl-a", "甲", params, True), "admin-synth")
        store.save(PaperLayoutTemplate("tpl-b", "乙", other, True), "admin-synth")
        self.assertFalse(store.get("tpl-a").is_default)
        self.assertEqual(store.get_default().template_id, "tpl-b")
        self.assertEqual([row.template_id for row in store.list_all()], ["tpl-a", "tpl-b"])
        again = list_templates(store)
        self.assertFalse(again.value[0]["is_default"])
        self.assertTrue(again.value[2]["is_default"])
        self.assertEqual(effective_layout(None, store).value.header_x, 96)
        self.assertEqual(effective_layout("tpl-a", store).value.header_x, 72)
        self.assertEqual(effective_layout(BUILTIN_ID, store).value.header_x, load_layout().header_x)
        self.assertEqual(effective_layout(None, None).value.header_x, load_layout().header_x)
        missing = effective_layout("tpl-missing", store)
        self.assertEqual(missing.code, "not_found")
        self.assertEqual(effective_layout("tpl-a", None).code, "not_found")
        self.assertTrue(store.set_default(BUILTIN_ID, "admin-synth"))
        self.assertIsNone(store.get_default())
        self.assertFalse(store.set_default("tpl-missing", "admin-synth"))
        self.assertTrue(store.set_default("tpl-a", "admin-synth"))
        protected = remove_template("tpl-a", store)
        self.assertEqual(protected.code, "default_template_protected")
        self.assertEqual(remove_template(BUILTIN_ID, store).code, "default_template_protected")
        self.assertEqual(remove_template("tpl-missing", store).code, "not_found")
        self.assertEqual(update_template(BUILTIN_ID, "甲", _raw(), False, "admin-synth", store).code, "validation_failed")
        self.assertTrue(store.delete("tpl-b"))
        self.assertFalse(store.delete("tpl-b"))


class LayoutTemplateHttpTest(unittest.TestCase):
    def test_teacher_can_read_and_cannot_write(self) -> None:
        app = _app()
        with TestClient(app) as client:
            naked = client.get("/api/layout/templates")
            self.assertEqual(naked.status_code, 401)
            self.assertEqual(naked.json()["code"], "unauthenticated")
            token = _login(client, ACTOR_TEACHER_ID, SYNTH_SECRET)
            listed = client.get("/api/layout/templates")
            self.assertEqual(listed.status_code, 200, listed.text)
            rows = listed.json()["templates"]
            self.assertEqual(rows[0]["template_id"], BUILTIN_ID)
            self.assertTrue(rows[0]["is_default"])
            self.assertIn("params", rows[0])
            self.assertNotIn("qr_x", rows[0]["params"])
            refused = client.post(
                "/api/admin/layout/templates",
                json={"name": "合成模板", "params": _raw(), "is_default": False},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(refused.status_code, 403)
            self.assertEqual(refused.json()["code"], "permission_denied")

        with TestClient(app) as admin:
            admin_token = _login_admin(admin)
            missing_csrf = admin.post(
                "/api/admin/layout/templates",
                json={"name": "合成模板", "params": _raw(), "is_default": False},
            )
            self.assertEqual(missing_csrf.status_code, 403)
            self.assertEqual(missing_csrf.json()["code"], "csrf")
            builtin = admin.delete(
                "/api/admin/layout/templates/" + BUILTIN_ID,
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(builtin.status_code, 409)
            self.assertEqual(builtin.json()["code"], "default_template_protected")
            low = admin.post(
                "/api/admin/layout/templates",
                json={"name": "合成模板", "params": _raw(margin_left=23), "is_default": False},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(low.status_code, 400)
            self.assertEqual(low.json()["code"], "validation_failed")
            self.assertIn("margin_left", low.json()["message"])
            created = admin.post(
                "/api/admin/layout/templates",
                json={"name": "合成模板", "params": _raw(), "is_default": True},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(created.status_code, 201, created.text)
            template_id = created.json()["template_id"]
            self.assertTrue(template_id.startswith("tpl-"))
            held = admin.delete(
                "/api/admin/layout/templates/" + template_id,
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(held.status_code, 409)
            self.assertEqual(held.json()["code"], "default_template_protected")
            restored = admin.post(
                "/api/admin/layout/templates/" + BUILTIN_ID + "/default",
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(restored.status_code, 200, restored.text)
            removed = admin.delete(
                "/api/admin/layout/templates/" + template_id,
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(removed.status_code, 200, removed.text)
            absent = admin.delete(
                "/api/admin/layout/templates/" + template_id,
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(absent.status_code, 404)
            self.assertEqual(absent.json()["code"], "not_found")
            locked = admin.put(
                "/api/admin/layout/templates/" + BUILTIN_ID,
                json={"name": "合成模板", "params": _raw(), "is_default": False},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(locked.status_code, 400)
            self.assertEqual(locked.json()["message"], "builtin-default 不能修改")
        actions = [row.action for row in app.state.loop.identity.audits.rows]
        self.assertIn("layout_template_created", actions)
        self.assertIn("layout_template_default_set", actions)
        self.assertIn("layout_template_deleted", actions)
        created_row = next(row for row in app.state.loop.identity.audits.rows if row.action == "layout_template_created")
        self.assertEqual(created_row.target_kind, "layout_template")
        self.assertNotIn(_STEM, created_row.detail_json)

    def test_draft_preview_draws_pdf_and_writes_nothing(self) -> None:
        app = _app()
        app.state.loop.approvals.put(_snapshot(question_approved=False, answer_approved=False))
        papers_before = len(app.state.loop.practice.list_papers())
        files_before = len(app.state.loop.files._items)
        with TestClient(app) as admin:
            token = _login_admin(admin)
            audits_before = len(app.state.loop.identity.audits.rows)
            drawn = admin.post(
                "/api/admin/layout/preview",
                json={"question_version_ids": [_VERSION], "draft_params": _raw(header_x=72)},
                headers={"X-K12-CSRF": token},
            )
        self.assertEqual(drawn.status_code, 200, drawn.content[:120])
        self.assertEqual(drawn.headers["content-type"], "application/pdf")
        self.assertTrue(drawn.content.startswith(b"%PDF-"))
        self.assertIn(b"preview", drawn.content)
        self.assertNotIn(b"preview-0001", drawn.content)
        self.assertEqual(len(app.state.loop.practice.list_papers()), papers_before)
        self.assertEqual(len(app.state.loop.files._items), files_before)
        self.assertEqual(len(app.state.loop.identity.audits.rows), audits_before)
        self.assertFalse(any("preview" in row.action or row.action.startswith("layout_template_") for row in app.state.loop.identity.audits.rows))

    def test_issued_paper_keeps_its_layout_after_the_template_changes(self) -> None:
        app = _app()
        app.state.loop.approvals.put(_snapshot())
        app.state.loop.publications.put(
            Publication(
                publication_id="pub-" + _VERSION,
                question_version_id=_VERSION,
                answer_version_id="a-" + _VERSION,
                subject_id=_SUBJECT,
                status="active",
            )
        )
        with TestClient(app) as client:
            admin_token = _login_admin(client)
            created = client.post(
                "/api/admin/layout/templates",
                json={
                    "name": "合成窄页眉",
                    "params": _raw(header_x=72, large_height=240),
                    "is_default": False,
                },
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(created.status_code, 201, created.text)
            template_id = created.json()["template_id"]
            teacher = _login(client, ACTOR_TEACHER_ID, SYNTH_SECRET)
            missing = client.post(
                "/api/practice/papers",
                json=_issue("tpl-missing"),
                headers={"X-K12-CSRF": teacher},
            )
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.json()["code"], "not_found")
            self.assertEqual(len(app.state.loop.practice.list_papers()), 0)
            opened = client.post(
                "/api/practice/papers",
                json=_issue(template_id),
                headers={"X-K12-CSRF": teacher},
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            self.assertIsNone(opened.json()["render_code"])
            paper_id = opened.json()["paper_id"]
            frozen = app.state.loop.practice.get_paper(paper_id)
            self.assertEqual(frozen.layout_template_id, "layout-synth")
            self.assertEqual(json.loads(frozen.layout_params)["header"]["x"], 72.0)
            boxes = _boxes(app, paper_id)
            self.assertTrue(boxes)
            self.assertEqual(boxes[0][4], "large")
            self.assertEqual(boxes[0][3], 240)
            pdf = app.state.loop.files.read(frozen.file_id)
            self.assertIsNotNone(pdf)
            self.assertTrue(pdf.startswith(b"%PDF-"))
            admin_token = _login(client, "admin", "admin-pass2")
            updated = client.put(
                "/api/admin/layout/templates/" + template_id,
                json={
                    "name": "合成窄页眉",
                    "params": _raw(header_x=96, large_height=200),
                    "is_default": False,
                },
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(updated.status_code, 200, updated.text)
            held = app.state.loop.practice.get_paper(paper_id)
            self.assertEqual(held.layout_params, frozen.layout_params)
            self.assertEqual(_boxes(app, paper_id), boxes)
            teacher = _login(client, ACTOR_TEACHER_ID, SYNTH_SECRET)
            second = client.post(
                "/api/practice/papers",
                json=_issue(template_id),
                headers={"X-K12-CSRF": teacher},
            )
            self.assertEqual(second.status_code, 200, second.text)
            newer = app.state.loop.practice.get_paper(second.json()["paper_id"])
            self.assertEqual(json.loads(newer.layout_params)["header"]["x"], 96.0)
            self.assertEqual(_boxes(app, newer.paper_id)[0][3], 200)
            self.assertEqual(app.state.loop.practice.get_paper(paper_id).layout_params, frozen.layout_params)
            self.assertEqual(_boxes(app, paper_id), boxes)
        updated_row = next(row for row in app.state.loop.identity.audits.rows if row.action == "layout_template_updated")
        self.assertEqual(updated_row.target_kind, "layout_template")
        self.assertEqual(updated_row.target_id, template_id)
        self.assertNotIn(_STEM, updated_row.detail_json)
        self.assertNotIn(_ANSWER, updated_row.detail_json)


class PgLayoutTemplateContractTest(unittest.TestCase):
    def test_atomic_default_switch_and_crud(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        if _database_name(dsn) in {"k12", "k12_trial"}:
            self.skipTest("refusing the local database")
        _pg_round_trip(dsn)


def _issue(template_id: str) -> dict[str, object]:
    return {
        "student_id": "student-synth",
        "subject_id": _SUBJECT,
        "question_version_id": _VERSION,
        "review_version_id": "rev-synth-l3",
        "template_id": template_id,
    }


def _boxes(app: object, paper_id: str) -> tuple[tuple[float, float, float, float, str], ...]:
    rows = app.state.loop.items.items_of(paper_id)  # type: ignore[attr-defined]
    return tuple((box.x, box.y, box.w, box.h, box.kind) for row in rows for box in row.boxes)


def _snapshot(*, question_approved: bool = True, answer_approved: bool = True) -> ApprovalSnapshot:
    return ApprovalSnapshot(
        question_version_id=_VERSION,
        answer_version_id="a-" + _VERSION,
        asset_ids=(),
        layout_template_id="layout-synth",
        question_approved=question_approved,
        answer_approved=answer_approved,
        retired=False,
        subject_id=_SUBJECT,
        item_order=("sq-1",),
        stem=_STEM,
        answer_text=_ANSWER,
        type="solution",
    )


def _app() -> object:
    with mock.patch.dict(
        os.environ,
        {"K12_BOOTSTRAP_ADMIN_USERNAME": "admin", "K12_BOOTSTRAP_ADMIN_PASSWORD": "admin-pass1"},
    ):
        return create_app(seed=True)


def _login(client: TestClient, username: str, secret: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token


def _login_admin(client: TestClient) -> str:
    token = _login(client, "admin", "admin-pass1")
    changed = client.post(
        "/api/account/password",
        json={"old_secret": "admin-pass1", "new_secret": "admin-pass2"},
        headers={"X-K12-CSRF": token},
    )
    if changed.status_code != 200:
        raise AssertionError(changed.text)
    return _login(client, "admin", "admin-pass2")


def _database_name(dsn: str) -> str:
    if "://" in dsn:
        return dsn.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    for part in dsn.split():
        if part.startswith("dbname="):
            return part.split("=", 1)[1]
    return ""


def _pg_round_trip(dsn: str) -> None:
    import psycopg

    from backend.bootstrap.compose import repo_root
    from backend.bootstrap.migrate import migrate
    from backend.practice.adapters.pg_templates import PgLayoutTemplates

    migrate(dsn, repo_root(), "up")
    params = validate_template("甲", _raw(header_x=72)).value
    other = validate_template("乙", _raw(header_x=96, qr_x=200, qr_y=700)).value
    pool = _pool(dsn)
    store = PgLayoutTemplates(pool)
    try:
        _delete_own(dsn)
        store.save(PaperLayoutTemplate("tpl-l3test-a", "甲", params, True), "admin-synth")
        store.save(PaperLayoutTemplate("tpl-l3test-b", "乙", other, True), "admin-synth")
        found = store.get("tpl-l3test-b")
        if found is None or found.params != other or not found.is_default:
            raise AssertionError(found)
        first = store.get("tpl-l3test-a")
        if first is None or first.is_default:
            raise AssertionError(first)
        if store.get_default() is None or store.get_default().template_id != "tpl-l3test-b":
            raise AssertionError(store.get_default())
        if store.set_default("tpl-l3test-a", "admin-synth") is not True:
            raise AssertionError("set_default did not switch")
        if store.get("tpl-l3test-a").is_default is not True or store.get("tpl-l3test-b").is_default is not False:
            raise AssertionError("default flag was not exclusive")
        if store.set_default(BUILTIN_ID, "admin-synth") is not True or store.get_default() is not None:
            raise AssertionError("builtin default did not clear the flag")
        if store.set_default("tpl-l3test-missing", "admin-synth") is not False:
            raise AssertionError("missing id was accepted")
        if store.delete("tpl-l3test-a") is not True or store.get("tpl-l3test-a") is not None:
            raise AssertionError("delete did not remove the row")
        if store.delete("tpl-l3test-a") is not False:
            raise AssertionError("second delete reported a row")
        ids = [row.template_id for row in store.list_all() if row.template_id.startswith("tpl-l3test-")]
        if ids != ["tpl-l3test-b"]:
            raise AssertionError(ids)
    finally:
        _delete_own(dsn)
        pool.close()


def _delete_own(dsn: str) -> None:
    import psycopg

    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM paper_layout_template WHERE template_id LIKE %s", ("tpl-l3test-%",))


def _pool(dsn: str) -> object:
    from psycopg_pool import ConnectionPool

    return ConnectionPool(dsn, min_size=1, max_size=1, open=True)
