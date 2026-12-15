"""M04-C review desk. Memory and PostgreSQL share one scenario. HTTP stays offline."""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.knowledge.memory import MemoryKnowledgePoints, MemoryMethods, MemoryTagger
from backend.knowledge.memory_bank import MemoryKnowledgeBank
from backend.knowledge.models import KnowledgeCard, KnowledgeFault, KnowledgePoint, Method

_PNG = b"\x89PNG\r\n\x1a\n" + b"m04c-crop"
_JPEG = b"\xff\xd8\xff" + b"m04c-jpeg"
_SVG = b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"


def _fault(call) -> str:
    try:
        call()
    except KnowledgeFault as exc:
        if str(exc) != exc.code:
            raise AssertionError(exc.code) from exc
        return exc.code
    raise AssertionError("expected a knowledge fault")


def _point(point_id: str, subject: str, name: str, status: str = "approved") -> KnowledgePoint:
    return KnowledgePoint(point_id, subject, name, "有理数", status=status)


def _card(card_id: str, subject: str, title: str, origin: str, status: str = "") -> KnowledgeCard:
    return KnowledgeCard(card_id, "concept", subject, title, origin=origin, status=status)


def exercise(test: unittest.TestCase, points: object, methods: object, bank: object, prefix: str) -> None:
    subject = "m04c-" + prefix
    points.save(_point(prefix + "-abs", subject, "绝对值"))  # type: ignore[attr-defined]
    points.save(_point(prefix + "-near", subject, "绝对值的性质"))  # type: ignore[attr-defined]
    points.save(_point(prefix + "-gone", subject, "绝对值旧称", "retired"))  # type: ignore[attr-defined]
    points.save(_point(prefix + "-far", subject, "方程"))  # type: ignore[attr-defined]
    methods.save(Method(prefix + "-case", subject, "分类讨论"))  # type: ignore[attr-defined]

    bad = _card(prefix + "-bad", subject, "绝对值", "ocr", "approved")
    test.assertEqual(
        _fault(lambda: bank.create_card("admin", "admin-1", bad, (("识别正文", "x"),), confidence=1.2)),
        "validation_failed",
    )
    test.assertIsNone(points.by_id(prefix + "-bad"))  # type: ignore[attr-defined]

    stored, version = bank.create_card(
        "admin",
        "admin-1",
        bad,
        (("识别正文", "$$|a|$$"),),
        "七上",
        "12",
        "kcrop-crop0001",
        0.42,
        "符号不清",
    )
    test.assertEqual(stored.status, "pending_review")
    test.assertEqual(stored.active_version_no, 0)
    test.assertEqual(version.review_status, "pending_review")
    test.assertEqual(version.ocr_crop_file_id, "kcrop-crop0001")
    test.assertEqual(version.confidence, 0.42)
    test.assertEqual(version.uncertainty_reason, "符号不清")
    test.assertEqual(_fault(lambda: bank.review_queue("teacher", subject)), "permission_denied")

    queued = bank.review_queue("admin", subject)
    row = next(item for item in queued if item["card"].card_id == stored.card_id)
    test.assertEqual(row["pending"].version_no, 1)
    test.assertEqual(row["pending"].uncertainty_reason, "符号不清")
    kinds = {item["point_id"]: item["match_kind"] for item in row["similar_points"]}
    test.assertEqual(kinds[prefix + "-abs"], "exact")
    test.assertEqual(kinds[prefix + "-near"], "similar")
    test.assertNotIn(prefix + "-gone", kinds)
    test.assertNotIn(prefix + "-far", kinds)
    test.assertLessEqual(len(row["similar_points"]), 5)

    again, second = bank.add_version(
        "admin",
        "admin-1",
        stored.card_id,
        "绝对值修订",
        (("识别正文", "仍待核"),),
        "七上",
        "13",
        False,
        "kcrop-crop0001",
        0.2,
        "仍不确定",
    )
    test.assertEqual(again.status, "pending_review")
    test.assertEqual(again.active_version_no, 0)
    test.assertEqual(second.review_status, "pending_review")
    test.assertEqual(second.confidence, 0.2)
    test.assertEqual(bank.get_card("admin", "admin-1", stored.card_id)[1][0].ocr_crop_file_id, "kcrop-crop0001")

    revised = bank.review_queue("admin", subject)
    revised_row = next(item for item in revised if item["card"].card_id == stored.card_id)
    test.assertEqual(revised_row["pending"].version_no, 2)
    test.assertEqual(revised_row["pending"].uncertainty_reason, "仍不确定")
    revised_kinds = {item["point_id"]: item["match_kind"] for item in revised_row["similar_points"]}
    test.assertEqual(revised_kinds[prefix + "-abs"], "similar")
    test.assertNotIn(prefix + "-gone", revised_kinds)
    test.assertNotIn(prefix + "-far", revised_kinds)

    rejected, dropped = bank.reject_version("admin", "admin-1", stored.card_id, 2)
    test.assertEqual(dropped.review_status, "rejected")
    test.assertEqual(rejected.status, "draft")
    test.assertEqual(rejected.active_version_no, 0)
    stayed = next(item for item in bank.review_queue("admin", subject) if item["card"].card_id == stored.card_id)
    test.assertEqual(stayed["pending"].version_no, 1)
    test.assertEqual(stayed["card"].status, "draft")
    cleared, gone = bank.reject_version("admin", "admin-1", stored.card_id, 1)
    test.assertEqual(cleared.status, "draft")
    test.assertEqual(gone.review_status, "rejected")
    test.assertFalse(any(item["card"].card_id == stored.card_id for item in bank.review_queue("admin", subject)))
    test.assertEqual(_fault(lambda: bank.reject_version("teacher", "teacher-1", stored.card_id, 2)), "permission_denied")

    published, first = bank.create_card(
        "admin",
        "admin-1",
        _card(prefix + "-live", subject, "已发布绝对值", "manual"),
        (("正文", "v1 正文"),),
    )
    bank.approve_version("admin", "admin-1", published.card_id, first.version_no)
    suggested, pending = bank.add_version(
        "teacher",
        "teacher-1",
        published.card_id,
        "建议改掉的标题",
        (("正文", "v2 建议"),),
    )
    test.assertEqual(suggested.title, "已发布绝对值")
    test.assertEqual(suggested.status, "approved")
    test.assertEqual(suggested.active_version_no, 1)
    test.assertEqual(pending.review_status, "pending_review")
    waiting = next(item for item in bank.review_queue("admin", subject) if item["card"].card_id == published.card_id)
    test.assertEqual(waiting["pending"].title, "建议改掉的标题")
    test.assertEqual(waiting["active"].title, "已发布绝对值")
    test.assertEqual(waiting["card"].origin, "manual")

    kept, denied = bank.reject_version("admin", "admin-1", published.card_id, 2)
    test.assertEqual(kept.title, "已发布绝对值")
    test.assertEqual(kept.status, "approved")
    test.assertEqual(kept.active_version_no, 1)
    test.assertEqual(denied.review_status, "rejected")
    reread, versions = bank.get_card("admin", "admin-1", published.card_id)
    test.assertEqual(reread.title, "已发布绝对值")
    test.assertEqual(versions[0].title, "已发布绝对值")
    test.assertEqual(versions[0].sections[0][1], "v1 正文")
    test.assertEqual(versions[0].review_status, "approved")
    test.assertEqual(_fault(lambda: bank.reject_version("admin", "admin-1", published.card_id, 1)), "invalid")
    payload = bank.export_pack("admin", subject, False)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        text = archive.read("cards/" + prefix + "-live.md").decode("utf-8")
    test.assertIn("title: 已发布绝对值", text)
    test.assertIn("v1 正文", text)
    test.assertNotIn("建议改掉的标题", text)
    test.assertNotIn("v2 建议", text)

    draft, _pending = bank.create_card(
        "admin",
        "admin-1",
        _card(prefix + "-bind", subject, "绝对值", "ai_draft"),
        (("识别正文", "待绑定"),),
        confidence=0.0,
    )
    test.assertEqual(draft.status, "pending_review")
    bound = bank.bind_card("admin", "admin-1", draft.card_id, (prefix + "-abs",), prefix + "-case")
    test.assertEqual(bound.point_ids, (prefix + "-abs",))
    test.assertEqual(bound.method_id, prefix + "-case")
    test.assertEqual(bound.status, "pending_review")
    test.assertEqual(_fault(lambda: bank.bind_card("teacher", "teacher-1", draft.card_id, (prefix + "-abs",), "")), "permission_denied")
    approved, live = bank.approve_version("admin", "admin-1", draft.card_id, 1)
    test.assertEqual(approved.status, "approved")
    test.assertEqual(approved.active_version_no, 1)
    test.assertEqual(approved.point_ids, (prefix + "-abs",))
    test.assertEqual(live.review_status, "approved")
    test.assertEqual(live.sections[0][1], "待绑定")
    test.assertFalse(any(item["card"].card_id == draft.card_id for item in bank.review_queue("admin", subject)))

    stolen = "file-studentphoto0001"
    private = KnowledgeCard(prefix + "-own", "concept", subject, "私有卡", scope="teacher_private")
    test.assertEqual(
        _fault(lambda: bank.create_card("teacher", "teacher-1", private, (("正文", "a"),), ocr_crop_file_id=stolen)),
        "permission_denied",
    )
    test.assertEqual(_fault(lambda: bank.get_card("teacher", "teacher-1", private.card_id)), "not_found")
    owned, _owned_version = bank.create_card("teacher", "teacher-1", private, (("正文", "私有正文"),))
    test.assertEqual(
        _fault(
            lambda: bank.add_version(
                "teacher",
                "teacher-1",
                owned.card_id,
                "仍是私有",
                (("正文", "未改"),),
                "",
                "",
                False,
                stolen,
            )
        ),
        "permission_denied",
    )
    test.assertEqual(len(bank.get_card("teacher", "teacher-1", owned.card_id)[1]), 1)
    test.assertEqual(
        _fault(lambda: bank.create_card("admin", "admin-1", _card(prefix + "-forge", subject, "伪造切片", "ocr"), (("识别正文", "x"),), ocr_crop_file_id=stolen)),
        "validation_failed",
    )
    test.assertEqual(_fault(lambda: bank.get_card("admin", "admin-1", prefix + "-forge")), "not_found")
    test.assertEqual(_fault(lambda: bank.reject_version("admin", "admin-1", owned.card_id, 1)), "permission_denied")
    kept_private, private_versions = bank.get_card("teacher", "teacher-1", owned.card_id)
    test.assertEqual(kept_private.scope, "teacher_private")
    test.assertNotEqual(private_versions[0].review_status, "rejected")

    held, _held_v1 = bank.create_card(
        "admin",
        "admin-1",
        _card(prefix + "-hold", subject, "绝对值", "ocr"),
        (("识别正文", "v1 待核"),),
        ocr_crop_file_id="kcrop-hold0001",
        confidence=0.4,
        uncertainty_reason="初稿",
    )
    _revised, held_v2 = bank.add_version(
        "admin",
        "admin-1",
        held.card_id,
        "绝对值核验稿",
        (("识别正文", "v2 正文"),),
        "七上",
        "14",
        False,
        "kcrop-hold0001",
        0.4,
        "初稿",
    )
    test.assertEqual(held_v2.version_no, 2)
    test.assertEqual(held_v2.review_status, "pending_review")
    test.assertTrue(any(item["card"].card_id == held.card_id for item in bank.review_queue("admin", subject)))
    published_hold, live_hold = bank.approve_version("admin", "admin-1", held.card_id, 2)
    test.assertEqual(published_hold.status, "approved")
    test.assertEqual(published_hold.active_version_no, 2)
    test.assertEqual(live_hold.review_status, "approved")
    reread_hold, hold_versions = bank.get_card("admin", "admin-1", held.card_id)
    test.assertEqual(reread_hold.active_version_no, 2)
    test.assertEqual(hold_versions[0].version_no, 1)
    test.assertEqual(hold_versions[0].review_status, "pending_review")
    test.assertEqual(hold_versions[1].review_status, "approved")
    test.assertFalse(any(item["card"].card_id == held.card_id for item in bank.review_queue("admin", subject)))


class MemoryReviewTest(unittest.TestCase):
    def test_memory_review_desk(self) -> None:
        points = MemoryKnowledgePoints()
        methods = MemoryMethods()
        tagger = MemoryTagger(points, methods, _Quiet())
        bank = MemoryKnowledgeBank(points, methods, tagger)
        exercise(self, points, methods, bank, "mem")


class PgReviewTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        from psycopg_pool import ConnectionPool

        from backend.knowledge.pg import PgKnowledgePoints, PgMethods, PgQuestionTagger
        from backend.knowledge.pg_bank import PgKnowledgeBank

        self.pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)
        self.points = PgKnowledgePoints(self.pool)
        self.methods = PgMethods(self.pool)
        self.tagger = PgQuestionTagger(self.pool, self.points, self.methods, _Quiet())
        self.bank = PgKnowledgeBank(self.pool, self.points, self.methods, self.tagger)

    def tearDown(self) -> None:
        pool = getattr(self, "pool", None)
        if pool is not None:
            pool.close()

    def test_postgres_review_desk(self) -> None:
        exercise(self, self.points, self.methods, self.bank, "pg")


class HttpReviewTest(unittest.TestCase):
    def setUp(self) -> None:
        self._dsn = mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False)
        self._dsn.start()
        self.addCleanup(self._dsn.stop)

    def test_http_crop_queue_and_reject(self) -> None:
        app = create_app(seed=True)
        with TestClient(app) as admin, TestClient(app) as teacher:
            admin_token = _login(admin, ACTOR_ADMIN_ID)
            teacher_token = _login(teacher, ACTOR_TEACHER_ID)
            headers = {"X-K12-CSRF": admin_token}
            teacher_headers = {"X-K12-CSRF": teacher_token}
            refused = teacher.post("/api/knowledge/crop-images", files={"file": ("a.png", _PNG, "image/png")}, headers=teacher_headers)
            self.assertEqual(refused.status_code, 403)
            self.assertEqual(refused.json()["code"], "permission_denied")
            queue_refused = teacher.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertEqual(queue_refused.status_code, 403)
            svg = admin.post("/api/knowledge/crop-images", files={"file": ("a.svg", _SVG, "image/svg+xml")}, headers=headers)
            self.assertEqual(svg.status_code, 400)
            self.assertEqual(svg.json()["code"], "not_image")
            html = admin.post("/api/knowledge/crop-images", content=b"<html></html>", headers={**headers, "content-type": "text/html"})
            self.assertEqual(html.status_code, 400)
            self.assertEqual(html.json()["code"], "not_image")
            png = admin.post("/api/knowledge/crop-images", files={"file": ("a.png", _PNG, "image/png")}, headers=headers)
            self.assertEqual(png.status_code, 200, png.text)
            file_id = png.json()["file_id"]
            self.assertRegex(file_id, r"^kcrop-[0-9a-f]{16}$")
            jpeg = admin.post("/api/knowledge/crop-images", content=_JPEG, headers={**headers, "content-type": "image/jpeg"})
            self.assertEqual(jpeg.status_code, 200, jpeg.text)
            self.assertRegex(jpeg.json()["file_id"], r"^kcrop-[0-9a-f]{16}$")
            stolen = "file-studentphoto0001"
            teacher_card = teacher.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-own",
                    "card_type": "concept",
                    "subject_id": "m04c-http",
                    "title": "私有卡",
                    "scope": "teacher_private",
                    "origin": "manual",
                    "sections": [{"heading": "正文", "body": "a"}],
                    "ocr_crop_file_id": stolen,
                },
                headers=teacher_headers,
            )
            self.assertEqual(teacher_card.status_code, 403)
            self.assertEqual(teacher_card.json()["code"], "permission_denied")
            forged = admin.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-forge",
                    "card_type": "concept",
                    "subject_id": "m04c-http",
                    "title": "伪造切片",
                    "origin": "ocr",
                    "sections": [{"heading": "识别正文", "body": "x"}],
                    "ocr_crop_file_id": stolen,
                },
                headers=headers,
            )
            self.assertEqual(forged.status_code, 400)
            self.assertEqual(forged.json()["code"], "validation_failed")
            bare = admin.get("/api/knowledge/files/" + file_id)
            self.assertEqual(bare.status_code, 404)

            point = admin.post(
                "/api/knowledge/points",
                json={"point_id": "http-abs", "subject_id": "m04c-http", "name": "绝对值", "chapter_name": "有理数"},
                headers=headers,
            )
            self.assertEqual(point.status_code, 200, point.text)
            method = admin.post(
                "/api/knowledge/methods",
                json={"method_id": "http-case", "subject_id": "m04c-http", "display_name": "分类讨论"},
                headers=headers,
            )
            self.assertEqual(method.status_code, 200, method.text)
            high = admin.post(
                "/api/knowledge/cards",
                json={"card_id": "http-high", "card_type": "concept", "subject_id": "m04c-http", "title": "绝对值", "origin": "ocr", "confidence": 1.5},
                headers=headers,
            )
            self.assertEqual(high.status_code, 400)
            self.assertEqual(high.json()["code"], "validation_failed")
            created = admin.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-ocr",
                    "card_type": "concept",
                    "subject_id": "m04c-http",
                    "title": "绝对值",
                    "origin": "ocr",
                    "status": "approved",
                    "sections": [{"heading": "识别正文", "body": "$$|a|$$"}],
                    "source_book": "七上",
                    "source_page": "12",
                    "ocr_crop_file_id": file_id,
                    "confidence": 0.42,
                    "uncertainty_reason": "符号不清",
                },
                headers=headers,
            )
            self.assertEqual(created.status_code, 200, created.text)
            body = created.json()
            self.assertEqual(body["card"]["status"], "pending_review")
            self.assertEqual(body["card"]["active_version_no"], 0)
            self.assertEqual(body["latest_version"]["review_status"], "pending_review")
            self.assertEqual(body["latest_version"]["ocr_crop_file_id"], file_id)
            self.assertEqual(body["latest_version"]["confidence"], 0.42)
            self.assertEqual(body["latest_version"]["uncertainty_reason"], "符号不清")
            self.assertTrue(body["latest_version"]["has_crop_image"])
            image = admin.get("/api/knowledge/cards/http-ocr/versions/1/crop-image")
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image.headers["content-type"].split(";")[0], "image/png")
            self.assertEqual(image.headers["x-content-type-options"], "nosniff")
            self.assertTrue(image.content.startswith(b"\x89PNG"))
            from dataclasses import replace as replace_version

            bank = app.state.loop.knowledge_bank
            planted = replace_version(bank._versions["http-ocr"][0], ocr_crop_file_id="file-studentphoto0001")
            bank._versions["http-ocr"] = (planted,)
            secret = b"\xff\xd8\xffSTUDENT-PHOTO"
            app.state.loop.files.store_bytes("file-studentphoto0001", secret)
            leaked = admin.get("/api/knowledge/cards/http-ocr/versions/1/crop-image")
            self.assertEqual(leaked.status_code, 404)
            self.assertEqual(leaked.json()["code"], "not_found")
            self.assertNotIn(b"STUDENT-PHOTO", leaked.content)
            hidden = teacher.get("/api/knowledge/cards/http-ocr/versions/1/crop-image")
            self.assertEqual(hidden.status_code, 403)
            self.assertEqual(hidden.json()["code"], "permission_denied")
            teacher_approve = teacher.post("/api/knowledge/cards/http-ocr/versions/1/approve", headers=teacher_headers)
            self.assertEqual(teacher_approve.status_code, 403)
            teacher_reject = teacher.post("/api/knowledge/cards/http-ocr/versions/1/reject", headers=teacher_headers)
            self.assertEqual(teacher_reject.status_code, 403)

            queue = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertEqual(queue.status_code, 200, queue.text)
            item = next(row for row in queue.json()["items"] if row["card"]["card_id"] == "http-ocr")
            self.assertEqual(item["pending_version"]["confidence"], 0.42)
            self.assertTrue(item["pending_version"]["has_crop_image"])
            self.assertEqual(item["similar_points"][0]["point_id"], "http-abs")
            self.assertEqual(item["similar_points"][0]["match_kind"], "exact")

            bound = admin.put(
                "/api/knowledge/cards/http-ocr/binding",
                json={"point_ids": ["http-abs"], "method_id": "http-case"},
                headers=headers,
            )
            self.assertEqual(bound.status_code, 200, bound.text)
            self.assertEqual(bound.json()["card"]["point_ids"], ["http-abs"])
            self.assertEqual(bound.json()["card"]["status"], "pending_review")
            published = admin.post("/api/knowledge/cards/http-ocr/versions/1/approve", headers=headers)
            self.assertEqual(published.status_code, 200, published.text)
            self.assertEqual(published.json()["card"]["status"], "approved")
            self.assertEqual(published.json()["card"]["active_version_no"], 1)
            left = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertFalse(any(row["card"]["card_id"] == "http-ocr" for row in left.json()["items"]))

            standard = admin.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-live",
                    "card_type": "concept",
                    "subject_id": "m04c-http",
                    "title": "已发布绝对值",
                    "origin": "manual",
                    "sections": [{"heading": "正文", "body": "v1 正文"}],
                },
                headers=headers,
            )
            self.assertEqual(standard.status_code, 200, standard.text)
            approved = admin.post("/api/knowledge/cards/http-live/versions/1/approve", headers=headers)
            self.assertEqual(approved.status_code, 200, approved.text)
            suggestion = teacher.post(
                "/api/knowledge/cards/http-live/versions",
                json={"title": "建议改掉的标题", "sections": [{"heading": "正文", "body": "v2 建议"}]},
                headers=teacher_headers,
            )
            self.assertEqual(suggestion.status_code, 200, suggestion.text)
            self.assertEqual(suggestion.json()["card"]["title"], "已发布绝对值")
            self.assertEqual(suggestion.json()["card"]["active_version_no"], 1)
            self.assertEqual(suggestion.json()["latest_version"]["review_status"], "pending_review")
            listed = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            waiting = next(row for row in listed.json()["items"] if row["card"]["card_id"] == "http-live")
            self.assertEqual(waiting["card"]["origin"], "manual")
            self.assertEqual(waiting["pending_version"]["title"], "建议改掉的标题")
            self.assertEqual(waiting["active_version"]["title"], "已发布绝对值")
            bounced = admin.post("/api/knowledge/cards/http-live/versions/2/reject", json={"reason": "看不清"}, headers=headers)
            self.assertEqual(bounced.status_code, 200, bounced.text)
            self.assertEqual(bounced.json()["card"]["title"], "已发布绝对值")
            self.assertEqual(bounced.json()["card"]["status"], "approved")
            self.assertEqual(bounced.json()["card"]["active_version_no"], 1)
            self.assertEqual(bounced.json()["versions"][0]["sections"][0]["body"], "v1 正文")
            self.assertEqual(bounced.json()["versions"][1]["review_status"], "rejected")
            blocked = admin.post("/api/knowledge/cards/http-live/versions/1/reject", headers=headers)
            self.assertEqual(blocked.status_code, 409)
            self.assertEqual(blocked.json()["code"], "invalid")
            gone = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertFalse(any(row["card"]["card_id"] == "http-live" for row in gone.json()["items"]))

            fresh = admin.post(
                "/api/knowledge/cards",
                json={"card_id": "http-fresh", "card_type": "concept", "subject_id": "m04c-http", "title": "新草稿", "origin": "ai_draft", "confidence": 1},
                headers=headers,
            )
            self.assertEqual(fresh.status_code, 200, fresh.text)
            self.assertEqual(fresh.json()["card"]["status"], "pending_review")
            returned = admin.post("/api/knowledge/cards/http-fresh/versions/1/reject", headers=headers)
            self.assertEqual(returned.status_code, 200, returned.text)
            self.assertEqual(returned.json()["card"]["status"], "draft")
            self.assertEqual(returned.json()["card"]["active_version_no"], 0)
            empty = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertFalse(any(row["card"]["card_id"] == "http-fresh" for row in empty.json()["items"]))

            owned = teacher.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-private",
                    "card_type": "concept",
                    "subject_id": "m04c-http",
                    "title": "教师私有",
                    "scope": "teacher_private",
                    "origin": "manual",
                    "sections": [{"heading": "正文", "body": "私有正文"}],
                },
                headers=teacher_headers,
            )
            self.assertEqual(owned.status_code, 200, owned.text)
            teacher_version = teacher.post(
                "/api/knowledge/cards/http-private/versions",
                json={"title": "仍是私有", "sections": [{"heading": "正文", "body": "未改"}], "ocr_crop_file_id": "file-studentphoto0001"},
                headers=teacher_headers,
            )
            self.assertEqual(teacher_version.status_code, 403)
            self.assertEqual(teacher_version.json()["code"], "permission_denied")
            private_reject = admin.post("/api/knowledge/cards/http-private/versions/1/reject", headers=headers)
            self.assertEqual(private_reject.status_code, 403)
            self.assertEqual(private_reject.json()["code"], "permission_denied")
            private_detail = teacher.get("/api/knowledge/cards/http-private")
            self.assertEqual(private_detail.status_code, 200, private_detail.text)
            self.assertNotEqual(private_detail.json()["versions"][0]["review_status"], "rejected")

            hold = admin.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-hold",
                    "card_type": "concept",
                    "subject_id": "m04c-http",
                    "title": "绝对值",
                    "origin": "ocr",
                    "sections": [{"heading": "识别正文", "body": "v1 待核"}],
                    "ocr_crop_file_id": file_id,
                    "confidence": 0.4,
                    "uncertainty_reason": "初稿",
                },
                headers=headers,
            )
            self.assertEqual(hold.status_code, 200, hold.text)
            revised = admin.post(
                "/api/knowledge/cards/http-hold/versions",
                json={
                    "title": "绝对值核验稿",
                    "sections": [{"heading": "识别正文", "body": "v2 正文"}],
                    "ocr_crop_file_id": file_id,
                    "confidence": 0.4,
                    "uncertainty_reason": "初稿",
                },
                headers=headers,
            )
            self.assertEqual(revised.status_code, 200, revised.text)
            self.assertEqual(revised.json()["latest_version"]["version_no"], 2)
            self.assertEqual(revised.json()["latest_version"]["review_status"], "pending_review")
            waiting_hold = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertTrue(any(row["card"]["card_id"] == "http-hold" for row in waiting_hold.json()["items"]))
            approved_hold = admin.post("/api/knowledge/cards/http-hold/versions/2/approve", headers=headers)
            self.assertEqual(approved_hold.status_code, 200, approved_hold.text)
            self.assertEqual(approved_hold.json()["card"]["active_version_no"], 2)
            detail = admin.get("/api/knowledge/cards/http-hold")
            self.assertEqual(detail.json()["card"]["active_version_no"], 2)
            self.assertEqual(detail.json()["versions"][0]["review_status"], "pending_review")
            self.assertEqual(detail.json()["versions"][1]["review_status"], "approved")
            left_hold = admin.get("/api/knowledge/review-queue?subject_id=m04c-http")
            self.assertFalse(any(row["card"]["card_id"] == "http-hold" for row in left_hold.json()["items"]))


class _NoRow:
    """Pool stand-in: a files lookup returns no row and never opens PostgreSQL."""

    def connection(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def transaction(self):
        return self

    def execute(self, *_args, **_kwargs):
        return self

    def fetchone(self):
        return None


class CropBytesTest(unittest.TestCase):
    def test_pg_files_reads_kcrop_without_a_files_row(self) -> None:
        from backend.practice.adapters.pg_files import PgFiles

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        files = PgFiles(_NoRow(), Path(directory.name))
        file_id = "kcrop-" + hashlib.sha256(_PNG).hexdigest()[:16]
        files.store_bytes(file_id, _PNG)
        self.assertEqual(files.read(file_id), _PNG)
        self.assertIsNone(files.read("file-" + "ab" * 8))


class _Quiet:
    def log(self, event: str) -> None:
        return None


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])
