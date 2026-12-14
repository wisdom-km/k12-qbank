"""M02-A locks: batch issue resume, student create key, roster import binding.

These assertions describe the approved target. On the pre-fix baseline they fail.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET


def _env() -> mock._patch:
    return mock.patch.dict(
        os.environ,
        {
            "K12_PG_DSN": "",
            "K12_ENV": "development",
            "K12_LOG_FILE": "0",
            "K12_AI_PROVIDER": "mock",
            "K12_OPENAPI": "",
            "K12_SESSION_SECURE": "",
            "K12_CONFIG_KEY": "",
        },
        clear=False,
    )


def _login(client: TestClient, username: str, secret: str = SYNTH_SECRET) -> str:
    response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _paper_count(client: TestClient) -> int:
    listed = client.get("/api/practice/papers")
    if listed.status_code != 200:
        raise AssertionError(listed.text)
    return int(listed.json()["count"])


def _student_names(client: TestClient, token: str) -> list[str]:
    listed = client.get("/api/students?status=active", headers=_csrf(token))
    if listed.status_code != 200:
        raise AssertionError(listed.text)
    return [str(row.get("name") or "") for row in listed.json()["students"]]


def _publish(client: TestClient, token: str) -> None:
    published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
    if published.status_code != 200:
        raise AssertionError(published.text)


def _batch_body(student_ids: list[str], operation_key: str, paper_title: str = "练习") -> dict[str, object]:
    return {
        "student_ids": student_ids,
        "subject_id": "math",
        "question_version_id": "q-v1",
        "review_version_id": "rev-1",
        "template_id": "builtin-default",
        "paper_title": paper_title,
        "operation_key": operation_key,
    }


def _student_body(name: str, external_id: str, operation_key: str) -> dict[str, object]:
    return {
        "name": name,
        "external_id": external_id,
        "class_name": "1班",
        "subject_ids": ["math"],
        "grade_code": 7,
        "enrolled_on": "2024-09-01",
        "auto_promote": True,
        "operation_key": operation_key,
    }


def _csv(external_id: str, name: str) -> bytes:
    text = (
        "学号,姓名,当前年级,班级,入学日期,报读学科,任课老师账号\n"
        + external_id
        + ","
        + name
        + ",六年级,1班,2024-09-01,数学,\n"
    )
    return text.encode("utf-8")


def _arm_second_student(client: TestClient, student_id: str) -> dict[str, bool]:
    practice = client.app.state.loop.practice
    original = practice.place_issued
    state = {"armed": True}

    def place_issued(paper: object, answer: object) -> None:
        if state["armed"] and str(getattr(paper, "student_id", "")) == student_id:
            state["armed"] = False
            raise RuntimeError("disk")
        original(paper, answer)

    practice.place_issued = place_issued  # type: ignore[method-assign]
    return state


class M02ABatchRosterImportTest(unittest.TestCase):
    def setUp(self) -> None:
        self._patch = _env()
        self._patch.start()
        self.app = create_app(seed=True)

    def tearDown(self) -> None:
        self._patch.stop()

    def test_mid_batch_failure_is_kept_and_retry_does_not_add_a_third_paper(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            before = _paper_count(client)
            _arm_second_student(client, "student-synth-2")
            body = _batch_body(["student-synth", "student-synth-2"], "op-m02a-two")
            first = client.post("/api/practice/papers/batch", json=body, headers=_csrf(token))
            added_after_fault = _paper_count(client) - before
            client.app.state.loop.practice.place_issued = client.app.state.loop.practice.place_issued  # noqa: B018
            # The fault disarms itself. The retry uses the same intent.
            second = client.post("/api/practice/papers/batch", json=body, headers=_csrf(token))
            added = _paper_count(client) - before
            looked = client.get("/api/practice/papers/batch/op-m02a-two", headers=_csrf(token))
        self.assertEqual(
            (first.status_code, added_after_fault, second.status_code, added, looked.status_code),
            (200, 1, 200, 2, 200),
            "first=" + str(first.status_code) + " " + first.text[:400]
            + " after_fault=" + str(added_after_fault)
            + " second=" + str(second.status_code) + " " + second.text[:240]
            + " added=" + str(added)
            + " get=" + str(looked.status_code) + " " + looked.text[:180],
        )
        payload = first.json()
        self.assertEqual(payload.get("status"), "partial_failed", payload)
        self.assertEqual(payload.get("succeeded_count"), 1, payload)
        self.assertEqual(payload.get("failed_count"), 1, payload)
        self.assertEqual(payload.get("operation_key"), "op-m02a-two")
        self.assertIn("student-synth-2", payload.get("retryable_student_ids") or [])
        self.assertEqual(added_after_fault, 1, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json().get("status"), "completed", second.text)
        self.assertEqual(added, 2, "retry must leave exactly two papers, not a third")
        first_ids = [row["paper_id"] for row in payload["papers"]]
        self.assertEqual(len(first_ids), 1)
        self.assertIn(first_ids[0], [row["paper_id"] for row in second.json()["papers"]])
        self.assertEqual(looked.status_code, 200, looked.text)
        self.assertEqual(looked.json().get("succeeded_count"), 2)

    def test_thirty_students_interrupted_then_retried_leave_thirty_papers(self) -> None:
        with TestClient(self.app) as client:
            admin = _login(client, ACTOR_ADMIN_ID)
            student_ids: list[str] = []
            for index in range(30):
                created = client.post(
                    "/api/students",
                    json=_student_body("m" + str(index), "m02a30-" + str(index), ""),
                    headers=_csrf(admin),
                )
                self.assertEqual(created.status_code, 200, created.text)
                student_id = str(created.json()["student_id"])
                student_ids.append(student_id)
                granted = client.post(
                    "/api/admin/grants",
                    json={"teacher_id": ACTOR_TEACHER_ID, "student_id": student_id, "subject_id": "math"},
                    headers=_csrf(admin),
                )
                self.assertEqual(granted.status_code, 200, granted.text)
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            before = _paper_count(client)
            practice = client.app.state.loop.practice
            original = practice.place_issued
            failed_ids = {student_ids[4], student_ids[17], student_ids[28]}
            seen: set[str] = set()

            def place_issued(paper: object, answer: object) -> None:
                student_id = str(getattr(paper, "student_id", ""))
                if student_id in failed_ids and student_id not in seen:
                    seen.add(student_id)
                    raise RuntimeError("disk")
                original(paper, answer)

            practice.place_issued = place_issued  # type: ignore[method-assign]
            body = _batch_body(student_ids, "op-m02a-thirty", "三十人")
            first = client.post("/api/practice/papers/batch", json=body, headers=_csrf(token))
            second = client.post("/api/practice/papers/batch", json=body, headers=_csrf(token))
            added = _paper_count(client) - before
            owned = [
                row
                for row in client.get("/api/practice/papers").json()["papers"]
                if row["student_id"] in set(student_ids)
            ]
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json().get("status"), "partial_failed", first.text)
        self.assertEqual(first.json().get("succeeded_count"), 27, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(added, 30, "retry must leave exactly thirty papers")
        self.assertEqual(len(owned), 30)
        self.assertEqual(len({row["paper_id"] for row in owned}), 30)

    def test_same_operation_key_rejects_a_different_intent(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            before = _paper_count(client)
            opened = client.post(
                "/api/practice/papers/batch",
                json=_batch_body(["student-synth", "student-synth-2"], "op-m02a-intent", "甲卷"),
                headers=_csrf(token),
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            after = _paper_count(client)
            conflict = client.post(
                "/api/practice/papers/batch",
                json=_batch_body(["student-synth", "student-synth-2"], "op-m02a-intent", "乙卷"),
                headers=_csrf(token),
            )
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json().get("code"), "batch_intent_conflict")
        self.assertEqual(_paper_count(client), after)
        self.assertEqual(after - before, 2)
        self.assertNotIn("student-synth", conflict.text)

    def test_unauthorized_student_writes_nothing_and_hides_the_id(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            before = _paper_count(client)
            denied = client.post(
                "/api/practice/papers/batch",
                json=_batch_body(["student-synth", "student-other"], "op-m02a-deny"),
                headers=_csrf(token),
            )
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json().get("code"), "unauthorized")
        self.assertNotIn("student-other", denied.text)
        self.assertEqual(_paper_count(client), before)

    def test_other_teacher_cannot_read_the_batch(self) -> None:
        with TestClient(self.app) as client:
            admin = _login(client, ACTOR_ADMIN_ID)
            hired = client.post(
                "/api/admin/teachers",
                json={"username": "other-m02a", "secret": "Otherpass12"},
                headers=_csrf(admin),
            )
            self.assertEqual(hired.status_code, 200, hired.text)
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            opened = client.post(
                "/api/practice/papers/batch",
                json=_batch_body(["student-synth"], "op-m02a-private", "单人"),
                headers=_csrf(token),
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            other = _login(client, "other-m02a", "Otherpass12")
            hidden = client.get("/api/practice/papers/batch/op-m02a-private", headers=_csrf(other))
            admin_again = _login(client, ACTOR_ADMIN_ID)
            visible = client.get("/api/practice/papers/batch/op-m02a-private", headers=_csrf(admin_again))
        self.assertIn(hidden.status_code, (403, 404), hidden.text)
        self.assertNotIn(opened.json()["papers"][0]["paper_id"], hidden.text)
        self.assertEqual(visible.status_code, 200, visible.text)
        self.assertEqual(visible.json().get("operation_key"), "op-m02a-private")

    def test_empty_external_id_reuses_one_student_for_the_same_operation_key(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            body = _student_body("空号甲", "", "op-m02a-create")
            first = client.post("/api/students", json=body, headers=_csrf(token))
            second = client.post("/api/students", json=body, headers=_csrf(token))
            names = _student_names(client, token)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertTrue(str(first.json().get("external_id") or "").strip())
        self.assertEqual(first.json()["student_id"], second.json()["student_id"])
        self.assertEqual(first.json()["external_id"], second.json()["external_id"])
        self.assertEqual(names.count("空号甲"), 1)

    def test_same_operation_key_rejects_a_different_student(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            first = client.post(
                "/api/students",
                json=_student_body("空号乙", "", "op-m02a-conflict"),
                headers=_csrf(token),
            )
            self.assertEqual(first.status_code, 200, first.text)
            conflict = client.post(
                "/api/students",
                json=_student_body("空号丙", "", "op-m02a-conflict"),
                headers=_csrf(token),
            )
            names = _student_names(client, token)
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json().get("code"), "student_create_conflict")
        self.assertEqual(names.count("空号乙"), 1)
        self.assertNotIn("空号丙", names)

    def test_import_without_a_preview_token_writes_nothing(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            before = _student_names(client, token)
            written = client.post(
                "/api/students/import?dry_run=0",
                files={"file": ("roster.csv", _csv("ext-m02a-bare", "裸写甲"), "text/csv")},
                headers=_csrf(token),
            )
            after = _student_names(client, token)
        self.assertEqual(written.status_code, 409, written.text)
        self.assertEqual(written.json().get("code"), "import_preview_required")
        self.assertNotIn("裸写甲", after)
        self.assertEqual(after, before)

    def test_preview_returns_a_binding_and_a_different_file_is_refused(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            preview = client.post(
                "/api/students/import?dry_run=1",
                files={"file": ("roster.csv", _csv("ext-m02a-a", "预演甲"), "text/csv")},
                headers=_csrf(token),
            )
            self.assertEqual(preview.status_code, 200, preview.text)
            body = preview.json()
            for key in ("file_sha256", "roster_revision", "plan_digest", "preview_token"):
                self.assertTrue(body.get(key), body)
            written = client.post(
                "/api/students/import?dry_run=0",
                data={
                    "preview_token": body["preview_token"],
                    "expected_file_sha256": body["file_sha256"],
                    "expected_plan_digest": body["plan_digest"],
                    "expected_roster_revision": body["roster_revision"],
                    "operation_key": "op-m02a-import-swap",
                },
                files={"file": ("roster.csv", _csv("ext-m02a-b", "预演乙"), "text/csv")},
                headers=_csrf(token),
            )
            names = _student_names(client, token)
        self.assertEqual(written.status_code, 409, written.text)
        self.assertEqual(written.json().get("code"), "import_preview_changed")
        self.assertNotIn("预演甲", names)
        self.assertNotIn("预演乙", names)

    def test_roster_change_after_preview_refuses_the_old_token(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            payload = _csv("ext-m02a-c", "预演丙")
            preview = client.post(
                "/api/students/import?dry_run=1",
                files={"file": ("roster.csv", payload, "text/csv")},
                headers=_csrf(token),
            )
            self.assertEqual(preview.status_code, 200, preview.text)
            body = preview.json()
            created = client.post(
                "/api/students",
                json=_student_body("中途丁", "ext-m02a-mid", ""),
                headers=_csrf(token),
            )
            self.assertEqual(created.status_code, 200, created.text)
            written = client.post(
                "/api/students/import?dry_run=0",
                data={
                    "preview_token": body.get("preview_token", ""),
                    "expected_file_sha256": body.get("file_sha256", ""),
                    "expected_plan_digest": body.get("plan_digest", ""),
                    "expected_roster_revision": body.get("roster_revision", ""),
                    "operation_key": "op-m02a-import-stale",
                },
                files={"file": ("roster.csv", payload, "text/csv")},
                headers=_csrf(token),
            )
            names = _student_names(client, token)
        self.assertEqual(written.status_code, 409, written.text)
        self.assertEqual(written.json().get("code"), "import_preview_changed")
        self.assertNotIn("预演丙", names)
        self.assertIn("中途丁", names)

    def test_bound_import_writes_once_and_replay_does_not_create_another(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            payload = _csv("ext-m02a-ok", "预演戊")
            preview = client.post(
                "/api/students/import?dry_run=1",
                files={"file": ("roster.csv", payload, "text/csv")},
                headers=_csrf(token),
            )
            self.assertEqual(preview.status_code, 200, preview.text)
            body = preview.json()
            form = {
                "preview_token": body["preview_token"],
                "expected_file_sha256": body["file_sha256"],
                "expected_plan_digest": body["plan_digest"],
                "expected_roster_revision": body["roster_revision"],
                "operation_key": "op-m02a-import-ok",
            }
            written = client.post(
                "/api/students/import?dry_run=0",
                data=form,
                files={"file": ("roster.csv", payload, "text/csv")},
                headers=_csrf(token),
            )
            replay = client.post(
                "/api/students/import?dry_run=0",
                data=form,
                files={"file": ("roster.csv", payload, "text/csv")},
                headers=_csrf(token),
            )
            names = _student_names(client, token)
        self.assertEqual(written.status_code, 200, written.text)
        self.assertTrue(written.json().get("applied"))
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json().get("created"), written.json().get("created"))
        self.assertEqual(names.count("预演戊"), 1)


if __name__ == "__main__":
    unittest.main()
