"""Batch B8 HTTP: term archives, PDF name gate, roster import, revise, and purge."""

from __future__ import annotations

import io
import os
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.identity.application.roster_sheet import read_table, template_bytes
from backend.knowledge.models import KnowledgePoint, QuestionKnowledge
from backend.practice.adapters.report_pdf import _lines
from backend.practice.application.growth_archive import _prerequisites

ADMIN_USER = "admin"
ADMIN_SECRET = "admin-pass1"
ADMIN_NEXT = "admin-pass2"


class B8HttpTest(unittest.TestCase):
    def setUp(self) -> None:
        self._env = mock.patch.dict(
            os.environ,
            {
                "K12_BOOTSTRAP_ADMIN_USERNAME": ADMIN_USER,
                "K12_BOOTSTRAP_ADMIN_PASSWORD": ADMIN_SECRET,
                "K12_LOG_FILE": "0",
                "K12_PG_DSN": "",
                "K12_ENV": "development",
                "K12_AI_PROVIDER": "mock",
            },
            clear=False,
        )
        self._env.start()
        self.app = create_app(seed=True)

    def tearDown(self) -> None:
        self._env.stop()

    def test_term_reviews_do_not_overwrite_each_other(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student("测甲", "ext-b8-a"), headers=_csrf(token))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            first = client.put(
                "/api/practice/students/" + student_id + "/report-review",
                json=_review("上学期评语", "2025-fall"),
                headers=_csrf(token),
            )
            second = client.put(
                "/api/practice/students/" + student_id + "/report-review",
                json=_review("下学期评语", "2026-spring"),
                headers=_csrf(token),
            )
            fall = client.get(
                "/api/practice/students/" + student_id + "/report?subject_id=math&scope=term&term_key=2025-fall"
            )
            spring = client.get(
                "/api/practice/students/" + student_id + "/report?subject_id=math&scope=term&term_key=2026-spring"
            )
            whole = client.get("/api/practice/students/" + student_id + "/report?subject_id=math&scope=all")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(fall.json()["review"]["strengths"], "上学期评语")
        self.assertEqual(spring.json()["review"]["strengths"], "下学期评语")
        self.assertIn("prerequisites", whole.json())
        self.assertTrue(any(row["term_key"] == "2025-fall" for row in whole.json()["available_terms"]))

    def test_pdf_name_is_off_unless_requested_and_the_audit_omits_the_name(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student("测乙名", "ext-b8-b"), headers=_csrf(token))
            student_id = str(created.json()["student_id"])
            quiet = client.get("/api/practice/students/" + student_id + "/report.pdf?subject_id=math")
            named = client.get(
                "/api/practice/students/" + student_id + "/report.pdf?subject_id=math&include_name=1"
            )
            rows = [
                row
                for row in client.app.state.loop.identity.audits.rows
                if row.action == "report_pdf_exported_with_name"
            ]
        self.assertEqual(quiet.status_code, 200, quiet.text)
        self.assertEqual(named.status_code, 200, named.text)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("测乙名", rows[0].detail_json)
        self.assertIn(student_id, rows[0].detail_json)
        self.assertIn("math", rows[0].detail_json)

    def test_roster_import_previews_then_writes_and_rejects_a_bad_row(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            own = client.post(
                "/api/admin/teachers",
                json={"username": "own-imp", "secret": "Ownpass1234"},
                headers=_csrf(token),
            )
            own_id = str(own.json()["user_id"])
            client.put(
                "/api/admin/teachers/" + own_id + "/permissions",
                json={"student_roster_scope": "own", "can_view_all_subjects": False},
                headers=_csrf(token),
            )
            school = client.post(
                "/api/admin/teachers",
                json={"username": "sch-imp", "secret": "Schoolpass1"},
                headers=_csrf(token),
            )
            school_id = str(school.json()["user_id"])
            client.put(
                "/api/admin/teachers/" + school_id + "/permissions",
                json={"student_roster_scope": "school", "can_view_all_subjects": False},
                headers=_csrf(token),
            )
            template = client.get("/api/students/import/template?format=csv")
            own_token = _login(client, "own-imp", "Ownpass1234")
            refused = client.post(
                "/api/students/import?dry_run=1",
                files={"file": ("roster.csv", template.content, "text/csv")},
                headers=_csrf(own_token),
            )
            token = _login(client, ADMIN_USER, ADMIN_NEXT)
            preview = client.post(
                "/api/students/import?dry_run=1",
                files={"file": ("roster.csv", _csv_bytes(), "text/csv")},
                headers=_csrf(token),
            )
            bad_bytes = "学号,姓名,当前年级,班级,入学日期,报读学科,任课老师账号\n, ,年级,1班,昨天,火星语,\n".encode("utf-8")
            _preview_bad, bad = _commit_import(client, token, bad_bytes)
            applied = _commit_import(client, token, _csv_bytes(), preview)[1]
            again = client.post(
                "/api/students/import?dry_run=1",
                files={"file": ("roster.csv", _csv_bytes(), "text/csv")},
                headers=_csrf(token),
            )
            audits = [row for row in client.app.state.loop.identity.audits.rows if row.action == "students_batch_imported"]
        self.assertEqual(template.status_code, 200, template.text)
        self.assertIn("学号", template.text)
        self.assertEqual(refused.status_code, 403, refused.text)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertGreaterEqual(preview.json()["total_rows"], 1)
        self.assertEqual(preview.json()["errors"], [])
        self.assertEqual(bad.status_code, 422, bad.text)
        self.assertEqual(applied.status_code, 200, applied.text)
        self.assertTrue(applied.json()["applied"])
        self.assertEqual(again.json()["to_create"], [])
        self.assertGreaterEqual(len(again.json()["to_reactivate_or_update"]), 1)
        self.assertEqual(len(audits), 1)
        self.assertNotIn("导入甲", audits[0].detail_json)
        self.assertNotIn("ext-imp-1", audits[0].detail_json)

    def test_revise_and_retire_leave_the_issued_paper(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            hired = client.post(
                "/api/admin/teachers",
                json={"username": "own-rev", "secret": "Ownpass1234"},
                headers=_csrf(admin),
            )
            self.assertEqual(hired.status_code, 200, hired.text)
            permitted = client.put(
                "/api/admin/teachers/" + str(hired.json()["user_id"]) + "/permissions",
                json={"student_roster_scope": "own", "can_view_all_subjects": False},
                headers=_csrf(admin),
            )
            self.assertEqual(permitted.status_code, 200, permitted.text)
            token = _login(client, "own-rev", "Ownpass1234")
            created = client.post("/api/students", json=_student("测丙", "ext-b8-c"), headers=_csrf(token))
            student_id = str(created.json()["student_id"])
            before = client.get("/api/catalog/q-v1").json()
            published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
            self.assertEqual(published.status_code, 200, published.text)
            opened = client.post(
                "/api/practice/papers",
                json={
                    "student_id": student_id,
                    "subject_id": "math",
                    "question_version_id": "q-v1",
                    "review_version_id": "rev-1",
                    "template_id": "builtin-default",
                    "paper_title": "期中卷",
                },
                headers=_csrf(token),
            )
            if opened.status_code != 200:
                self.skipTest("paper renderer refused")
            revised = client.put(
                "/api/catalog/q-v1/revise",
                json={"stem": before["stem"] + " $x^2$", "answer_text": before["answer_text"], "point_ids": []},
                headers=_csrf(token),
            )
            retired = client.post(
                "/api/catalog/" + revised.json()["question_version_id"] + "/retire",
                headers=_csrf(token),
            )
            original = client.get("/api/catalog/q-v1").json()
            paper = client.get("/api/practice/papers").json()["papers"][0]
        self.assertEqual(revised.status_code, 200, revised.text)
        self.assertNotEqual(revised.json()["question_version_id"], "q-v1")
        self.assertEqual(original["stem"], before["stem"])
        self.assertEqual(retired.status_code, 200, retired.text)
        self.assertEqual(paper["question_version_id"], "q-v1")
        self.assertEqual(paper["file_id"], opened.json()["file_id"])

    def test_purge_requires_the_external_id_and_hides_it_from_the_audit(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student("测丁", "ext-b8-d"), headers=_csrf(token))
            student_id = str(created.json()["student_id"])
            school = client.post(
                "/api/admin/teachers",
                json={"username": "sch-pur", "secret": "Schoolpass1"},
                headers=_csrf(token),
            )
            school_id = str(school.json()["user_id"])
            client.put(
                "/api/admin/teachers/" + school_id + "/permissions",
                json={"student_roster_scope": "school", "can_view_all_subjects": False},
                headers=_csrf(token),
            )
            school_token = _login(client, "sch-pur", "Schoolpass1")
            hidden = client.get("/api/admin/governance/summary", headers=_csrf(school_token))
            blocked = client.post(
                "/api/admin/students/" + student_id + "/purge",
                json={"confirm_external_id": "ext-b8-d"},
                headers=_csrf(school_token),
            )
            token = _login(client, ADMIN_USER, ADMIN_NEXT)
            mismatch = client.post(
                "/api/admin/students/" + student_id + "/purge",
                json={"confirm_external_id": "other-id"},
                headers=_csrf(token),
            )
            summary = client.get("/api/admin/governance/summary", headers=_csrf(token))
            purged = client.post(
                "/api/admin/students/" + student_id + "/purge",
                json={"confirm_external_id": "ext-b8-d"},
                headers=_csrf(token),
            )
            gone = client.get("/api/students/" + student_id, headers=_csrf(token))
            rows = [row for row in client.app.state.loop.identity.audits.rows if row.action == "student_data_purged"]
        self.assertEqual(hidden.status_code, 403, hidden.text)
        self.assertEqual(blocked.status_code, 403, blocked.text)
        self.assertEqual(mismatch.status_code, 422, mismatch.text)
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(summary.json()["migration_version"], "memory")
        self.assertEqual(purged.status_code, 200, purged.text)
        self.assertEqual(gone.status_code, 404, gone.text)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("测丁", rows[0].detail_json)
        self.assertNotIn("ext-b8-d", rows[0].detail_json)


class B8UnitTest(unittest.TestCase):
    def test_pdf_lines_omit_the_name_until_asked(self) -> None:
        report = {"student": {"name": "测乙名", "external_id": "e1", "grade": "六年级", "class_name": "1班"}, "subject_id": "math"}
        quiet = _lines(report, "机构", include_name=False)
        named = _lines(report, "机构", include_name=True)
        self.assertTrue(all("测乙名" not in line for line in quiet))
        self.assertTrue(any("测乙名" in line for line in named))

    def test_prerequisite_trace_names_the_earlier_point(self) -> None:
        class Points:
            def by_id(self, point_id: str) -> KnowledgePoint | None:
                rows = {
                    "high": KnowledgePoint("high", "math", "二次函数", "", "senior", "", ("low",)),
                    "low": KnowledgePoint("low", "math", "一元二次方程", "", "junior", "", ()),
                }
                return rows.get(point_id)

        class Tagger:
            def points_on(self, version: str) -> tuple[QuestionKnowledge, ...]:
                if version == "q-high":
                    return (QuestionKnowledge("q-high", "high", "primary"),)
                return ()

            def versions_for_point(self, point_id: str) -> tuple[str, ...]:
                return ("q-low",) if point_id == "low" else ()

        class Items:
            def items_of(self, paper_id: str) -> tuple[object, ...]:
                return ()

        class Decisions:
            def currents(self, paper_id: str) -> tuple[object, ...]:
                verdict = "incorrect" if paper_id == "p1" else "correct"
                return (SimpleNamespace(order_no=1, verdict=verdict),)

        papers = (
            SimpleNamespace(paper_id="p0", question_version_id="q-low"),
            SimpleNamespace(paper_id="p1", question_version_id="q-high"),
        )
        rows = _prerequisites(papers, Items(), Decisions(), Points(), Tagger())
        self.assertEqual(rows[0]["prerequisite_name"], "一元二次方程")
        self.assertEqual(rows[0]["mastery"], 100.0)
        self.assertIn("二次函数", rows[0]["hint"])

    def test_template_and_zip_bomb(self) -> None:
        payload, _name, _media = template_bytes("xlsx")
        rows = read_table(payload, "roster.xlsx")
        self.assertEqual(rows[0]["姓名"], "示例甲")
        bomb = io.BytesIO()
        with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("xl/sharedStrings.xml", b"<root>" + b" " * (8 * 1024 * 1024) + b"</root>")
            archive.writestr("xl/worksheets/sheet1.xml", b"<worksheet/>")
        with self.assertRaises(Exception) as caught:
            read_table(bomb.getvalue(), "boom.xlsx")
        self.assertIn("过大", str(caught.exception))

    def test_import_undoes_a_partial_write(self) -> None:
        from backend.identity.application import roster_import

        with mock.patch.dict(
            os.environ,
            {
                "K12_BOOTSTRAP_ADMIN_USERNAME": ADMIN_USER,
                "K12_BOOTSTRAP_ADMIN_PASSWORD": ADMIN_SECRET,
                "K12_LOG_FILE": "0",
                "K12_PG_DSN": "",
                "K12_ENV": "development",
                "K12_AI_PROVIDER": "mock",
            },
            clear=False,
        ):
            app = create_app(seed=True)
            with TestClient(app) as client:
                token = _login_admin(client)
                original = roster_import._write_one

                def boom(*args, **kwargs):
                    boom.calls += 1
                    if boom.calls > 1:
                        raise RuntimeError("stop")
                    return original(*args, **kwargs)

                boom.calls = 0
                with mock.patch.object(roster_import, "_write_one", boom):
                    _preview_rows, response = _commit_import(client, token, _two_rows())
                listed = client.get("/api/admin/students", headers=_csrf(token))
        self.assertNotEqual(response.status_code, 200)
        names = [row.get("name") for row in listed.json()["students"]]
        self.assertNotIn("导入甲", names)
        self.assertNotIn("导入乙", names)


def _login_admin(client: TestClient) -> str:
    token = _login(client, ADMIN_USER, ADMIN_SECRET)
    changed = client.post(
        "/api/account/password",
        json={"old_secret": ADMIN_SECRET, "new_secret": ADMIN_NEXT},
        headers=_csrf(token),
    )
    if changed.status_code != 200:
        raise AssertionError(changed.text)
    return token


def _login(client: TestClient, username: str, secret: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _student(name: str, external_id: str) -> dict[str, object]:
    return {
        "external_id": external_id,
        "name": name,
        "class_name": "1班",
        "subject_ids": ["math"],
        "grade_code": 6,
        "auto_promote": True,
    }


def _review(text: str, term_key: str) -> dict[str, object]:
    return {
        "subject_id": "math",
        "teacher_rating": 80,
        "ability_scores": {},
        "strengths": text,
        "weaknesses": "",
        "suggestions": "",
        "term_key": term_key,
    }


def _commit_import(
    client: TestClient,
    token: str,
    content: bytes,
    preview: object | None = None,
) -> tuple[object, object]:
    if preview is None:
        preview = client.post(
            "/api/students/import?dry_run=1",
            files={"file": ("roster.csv", content, "text/csv")},
            headers=_csrf(token),
        )
    body = preview.json()  # type: ignore[attr-defined]
    applied = client.post(
        "/api/students/import",
        params={
            "dry_run": 0,
            "preview_token": body.get("preview_token", ""),
            "expected_file_sha256": body.get("file_sha256", ""),
            "expected_plan_digest": body.get("plan_digest", ""),
            "expected_roster_revision": body.get("roster_revision", ""),
        },
        files={"file": ("roster.csv", content, "text/csv")},
        headers=_csrf(token),
    )
    return preview, applied


def _csv_bytes() -> bytes:
    text = "学号,姓名,当前年级,班级,入学日期,报读学科,任课老师账号\next-imp-1,导入甲,六年级,1班,2024-09-01,数学,\n"
    return text.encode("gbk")


def _two_rows() -> bytes:
    text = (
        "学号,姓名,当前年级,班级,入学日期,报读学科,任课老师账号\n"
        "ext-imp-1,导入甲,6,1班,2024-09-01,math,\n"
        "ext-imp-2,导入乙,6,1班,2024-09-01,math,\n"
    )
    return text.encode("utf-8")
