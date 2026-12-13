"""Public brand reads and admin logo writes. SVG never becomes a stored file."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

# The module builds its default app at import. Keep that import off a process DSN.
_PROCESS_DSN = os.environ.get("K12_PG_DSN")
os.environ["K12_PG_DSN"] = ""
try:
    from backend.bootstrap.http_app import create_app
    from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
finally:
    if _PROCESS_DSN is None:
        os.environ.pop("K12_PG_DSN", None)
    else:
        os.environ["K12_PG_DSN"] = _PROCESS_DSN

PNG = b"\x89PNG\r\n\x1a\n" + b"unit-png"
JPEG = b"\xff\xd8\xff" + b"unit-jpeg"
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"unit-webp"
SVG = b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"


class BrandingHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        self._dsn = mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False)
        self._dsn.start()
        self.addCleanup(self._dsn.stop)

    def test_admin_login_uses_memory_when_process_dsn_is_a_placeholder(self) -> None:
        """M00-B. A process DSN must not skip the synthetic admin on this memory app."""
        placeholder = "postgresql://k12:placeholder@127.0.0.1:1/k12_not_used"
        with mock.patch.dict(os.environ, {"K12_PG_DSN": placeholder}, clear=False):
            with mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False):
                self.assertEqual(os.environ.get("K12_PG_DSN", ""), "")
                app = create_app(seed=True)
                self.assertIsNotNone(app.state.loop.identity.audits.rows)
                with TestClient(app) as client:
                    token = _login(client, ACTOR_ADMIN_ID)
                    public = client.get("/api/branding")
                self.assertTrue(token)
                self.assertEqual(public.status_code, 200)
                self.assertEqual(public.json()["org_name"], "番茄教育")
            self.assertEqual(os.environ.get("K12_PG_DSN"), placeholder)

    def test_public_read_starts_at_the_default_and_hides_bytes(self) -> None:
        with TestClient(create_app(seed=True)) as client:
            body = client.get("/api/branding")
            self.assertEqual(body.status_code, 200)
            self.assertEqual(body.json()["org_name"], "番茄教育")
            self.assertEqual(body.json()["org_slogan"], "专注精准教学与学情成长")
            self.assertFalse(body.json()["has_logo"])
            self.assertIsNone(body.json()["logo_url"])
            self.assertNotIn("logo_bytes", body.json())
            missing = client.get("/api/branding/logo")
            self.assertEqual(missing.status_code, 404)

    def test_teacher_cannot_write_and_admin_text_is_public(self) -> None:
        with TestClient(create_app(seed=True)) as client:
            teacher = _login(client, ACTOR_TEACHER_ID)
            refused = client.put(
                "/api/admin/branding",
                json={"org_name": "合成机构", "org_slogan": "合成标语"},
                headers=_csrf(teacher),
            )
            self.assertEqual(refused.status_code, 403)
            admin = _login(client, ACTOR_ADMIN_ID)
            saved = client.put(
                "/api/admin/branding",
                json={"org_name": "  合成机构  ", "org_slogan": "合成标语"},
                headers=_csrf(admin),
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["org_name"], "合成机构")
            self.assertEqual(saved.json()["org_slogan"], "合成标语")
            public = client.get("/api/branding")
            self.assertEqual(public.json()["org_name"], "合成机构")
            blank = client.put(
                "/api/admin/branding",
                json={"org_name": "   ", "org_slogan": "合成标语"},
                headers=_csrf(admin),
            )
            self.assertEqual(blank.status_code, 400)
            self.assertEqual(blank.json()["code"], "validation_failed")
            long_name = client.put(
                "/api/admin/branding",
                json={"org_name": "名" * 41, "org_slogan": ""},
                headers=_csrf(admin),
            )
            self.assertEqual(long_name.status_code, 400)
            actions = [row.action for row in client.app.state.loop.identity.audits.rows]
            self.assertIn("branding_updated", actions)
            self.assertTrue(all(row.detail_json == "" for row in client.app.state.loop.identity.audits.rows if row.action == "branding_updated"))

    def test_logo_magic_rejects_svg_and_oversize_and_restores(self) -> None:
        with TestClient(create_app(seed=True)) as client:
            admin = _login(client, ACTOR_ADMIN_ID)
            svg = client.put(
                "/api/admin/branding/logo",
                content=SVG,
                headers={**_csrf(admin), "Content-Type": "image/svg+xml"},
            )
            self.assertEqual(svg.status_code, 400)
            self.assertEqual(svg.json()["code"], "validation_failed")
            disguised = client.put(
                "/api/admin/branding/logo",
                content=SVG,
                headers={**_csrf(admin), "Content-Type": "image/png"},
            )
            self.assertEqual(disguised.status_code, 400)
            mismatch = client.put(
                "/api/admin/branding/logo",
                content=PNG,
                headers={**_csrf(admin), "Content-Type": "image/jpeg"},
            )
            self.assertEqual(mismatch.status_code, 400)
            huge = b"\x89PNG\r\n\x1a\n" + (b"x" * (512 * 1024))
            over = client.put(
                "/api/admin/branding/logo",
                content=huge,
                headers={**_csrf(admin), "Content-Type": "image/png"},
            )
            self.assertEqual(over.status_code, 400)
            self.assertIsNone(client.app.state.loop.branding.logo())
            stored = client.put(
                "/api/admin/branding/logo",
                content=PNG,
                headers={**_csrf(admin), "Content-Type": "image/png"},
            )
            self.assertEqual(stored.status_code, 200, stored.text)
            self.assertTrue(stored.json()["has_logo"])
            self.assertTrue(str(stored.json()["logo_url"]).startswith("/api/branding/logo?v="))
            logo = client.get("/api/branding/logo")
            self.assertEqual(logo.status_code, 200)
            self.assertEqual(logo.content, PNG)
            self.assertEqual(logo.headers["content-type"].split(";", 1)[0], "image/png")
            self.assertEqual(logo.headers["x-content-type-options"], "nosniff")
            jpeg = client.put(
                "/api/admin/branding/logo",
                content=JPEG,
                headers={**_csrf(admin), "Content-Type": "image/jpeg"},
            )
            self.assertEqual(jpeg.status_code, 200, jpeg.text)
            webp = client.put(
                "/api/admin/branding/logo",
                content=WEBP,
                headers={**_csrf(admin), "Content-Type": "image/webp"},
            )
            self.assertEqual(webp.status_code, 200, webp.text)
            cleared = client.delete("/api/admin/branding/logo", headers=_csrf(admin))
            self.assertEqual(cleared.status_code, 200, cleared.text)
            self.assertFalse(cleared.json()["has_logo"])
            self.assertIsNone(cleared.json()["logo_url"])
            self.assertEqual(client.get("/api/branding/logo").status_code, 404)
            actions = [row.action for row in client.app.state.loop.identity.audits.rows]
            self.assertIn("branding_logo_updated", actions)
            self.assertIn("branding_logo_cleared", actions)


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}
