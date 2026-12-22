"""Tests for the Moonfactory Blender add-on.

The API client never imports Blender, so it runs here with
the HTTP layer stubbed. The Blender side (__init__.py) is
checked by structure: it parses, its bl_info and classes are
the ones the panel needs, and it imports the client. An
in-Blender click through is not claimed by these tests.

Run:  python3 -m unittest discover -s integrations/blender/tests
"""

import ast
import base64
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADDON_DIR = HERE.parent / "moonfactory_blender"
sys.path.insert(0, str(ADDON_DIR))

from api_client import ApiError, MoonfactoryClient  # noqa: E402

PNG_BYTES = b"\x89PNG\r\n\x1a\nfake-render-bytes"
GLB_BYTES = b"glTF\x02\x00\x00\x00fake-model"

CATALOG = {
    "models": [
        {"id": "seedance", "label": "Seedance 2.5"},
        {"id": "veo3", "label": "Veo 3.1"},
    ],
    "threed_models": [
        {"id": "tripo_h35_text", "label": "Tripo H3.5 Text to 3D",
         "kind": "text"},
        {"id": "tripo_h35_image", "label": "Tripo H3.5 Image to 3D",
         "kind": "image"},
        {"id": "rodin25_text", "label": "Rodin 2.5 Text to 3D",
         "kind": "text"},
    ],
}


class FakeOpener:
    """Records every call and answers from a route table of
    (method, path) to (status, payload) or raw bytes."""

    def __init__(self):
        self.calls = []
        self.routes = {}
        self.job_statuses = []

    def route(self, method, path, status, payload):
        self.routes[(method, path)] = (status, payload)

    def __call__(self, method, url, headers, body):
        path = url.replace("https://moonfactory.app", "")
        parsed = json.loads(body.decode()) if body else None
        self.calls.append({
            "method": method, "path": path,
            "headers": dict(headers), "body": parsed,
        })
        if path.startswith("/api/v1/jobs/") and method == "GET" \
                and not path.endswith("/file"):
            status = self.job_statuses.pop(0)
            job = {"job_id": "job1", "status": status}
            if status == "error":
                job["error"] = "the model refused the prompt"
            return 200, json.dumps(job).encode()
        if path.endswith("/file"):
            return 200, GLB_BYTES
        status, payload = self.routes.get(
            (method, path), (404, {"detail": "no such route"}))
        if isinstance(payload, bytes):
            return status, payload
        return status, json.dumps(payload).encode()


def make_client(opener):
    return MoonfactoryClient("mf_live_testkey", opener=opener,
                             sleeper=lambda seconds: None)


class CatalogTests(unittest.TestCase):
    def test_pickers_read_the_catalog(self):
        opener = FakeOpener()
        opener.route("GET", "/api/v1/models", 200, CATALOG)
        client = make_client(opener)
        catalog = client.get_catalog()
        self.assertEqual(
            client.video_models(catalog),
            [("seedance", "Seedance 2.5"), ("veo3", "Veo 3.1")])
        self.assertEqual(
            client.threed_models(catalog),
            [("tripo_h35_text", "Tripo H3.5 Text to 3D"),
             ("rodin25_text", "Rodin 2.5 Text to 3D")])

    def test_every_call_carries_the_key(self):
        opener = FakeOpener()
        opener.route("GET", "/api/v1/models", 200, CATALOG)
        make_client(opener).get_catalog()
        self.assertEqual(
            opener.calls[0]["headers"]["Authorization"],
            "Bearer mf_live_testkey")


class PrevizTests(unittest.TestCase):
    def test_submit_body_carries_the_render(self):
        opener = FakeOpener()
        opener.route("POST", "/api/v1/jobs", 200,
                     {"job_id": "job1", "status": "running"})
        client = make_client(opener)
        created = client.create_video_job(
            "seedance", "the car rolls forward", PNG_BYTES)
        self.assertEqual(created["job_id"], "job1")
        call = opener.calls[0]
        self.assertEqual(call["path"], "/api/v1/jobs")
        self.assertEqual(call["body"]["model"], "seedance")
        self.assertEqual(call["body"]["prompt"],
                         "the car rolls forward")
        self.assertEqual(
            call["body"]["start_image_png_b64"],
            base64.b64encode(PNG_BYTES).decode("ascii"))

    def test_poll_follows_status_to_done(self):
        opener = FakeOpener()
        opener.job_statuses = ["running", "queued", "done"]
        client = make_client(opener)
        seen = []
        job = client.wait_for_job("job1", on_status=seen.append)
        self.assertEqual(job["status"], "done")
        self.assertEqual(seen, ["running", "queued", "done"])

    def test_a_failed_job_speaks_its_error(self):
        opener = FakeOpener()
        opener.job_statuses = ["running", "error"]
        client = make_client(opener)
        with self.assertRaises(ApiError) as caught:
            client.wait_for_job("job1")
        self.assertIn("the model refused the prompt",
                      caught.exception.detail)

    def test_download_writes_the_file(self):
        opener = FakeOpener()
        client = make_client(opener)
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "nested" / "clip.mp4"
            written = client.download_job_file("job1", dest)
            self.assertEqual(written.read_bytes(), GLB_BYTES)


class ThreedTests(unittest.TestCase):
    def test_quote_runs_before_submit(self):
        opener = FakeOpener()
        opener.route("POST", "/api/v1/3d/quote", 200,
                     {"price_cents": 50.0})
        opener.route("POST", "/api/v1/3d", 200,
                     {"job_id": "job3d", "status": "running",
                      "charged_cents": 50.0})
        client = make_client(opener)
        quote, created = client.make_threed("tripo_h35_text",
                                            "a red chair")
        self.assertEqual(quote["price_cents"], 50.0)
        self.assertEqual(created["job_id"], "job3d")
        self.assertEqual(
            [call["path"] for call in opener.calls],
            ["/api/v1/3d/quote", "/api/v1/3d"])
        for call in opener.calls:
            self.assertEqual(call["body"]["threed_model"],
                             "tripo_h35_text")
            self.assertEqual(call["body"]["prompt"], "a red chair")

    def test_the_unproven_refusal_shows_its_words(self):
        opener = FakeOpener()
        opener.route("POST", "/api/v1/3d/quote", 200,
                     {"price_cents": 50.0})
        opener.route("POST", "/api/v1/3d", 503,
                     {"detail": "This model is not open for jobs yet."})
        client = make_client(opener)
        with self.assertRaises(ApiError) as caught:
            client.make_threed("tripo_h35_text", "a red chair")
        self.assertEqual(caught.exception.status, 503)
        self.assertEqual(caught.exception.detail,
                         "This model is not open for jobs yet.")


class GuardTests(unittest.TestCase):
    def test_no_key_refuses_before_any_call(self):
        opener = FakeOpener()
        client = MoonfactoryClient("  ", opener=opener,
                                   sleeper=lambda seconds: None)
        with self.assertRaises(ApiError):
            client.get_catalog()
        self.assertEqual(opener.calls, [])


class AddonStructureTests(unittest.TestCase):
    def test_the_blender_side_parses_and_registers(self):
        source = (ADDON_DIR / "__init__.py").read_text()
        tree = ast.parse(source)
        names = {node.name for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef,
                                     ast.ClassDef))}
        for needed in ("register", "unregister",
                       "MoonfactorySettings",
                       "MOONFACTORY_OT_fetch_models",
                       "MOONFACTORY_OT_previz",
                       "MOONFACTORY_OT_make_threed",
                       "VIEW3D_PT_moonfactory"):
            self.assertIn(needed, names)
        for needle in ('bl_idname = "moonfactory.fetch_models"',
                       'bl_idname = "moonfactory.generate_from_view"',
                       'bl_idname = "moonfactory.make_threed"',
                       'bl_category = "Moonfactory"',
                       '"name": "Moonfactory"',
                       "from .api_client import",
                       "bpy.ops.render.render(write_still=True)",
                       "bpy.ops.import_scene.gltf",
                       "create_video_job("):
            self.assertIn(needle, source)

    def test_the_committed_zip_matches_the_sources(self):
        zip_path = ADDON_DIR.parent / "moonfactory_blender.zip"
        self.assertTrue(zip_path.exists(),
                        "build the add-on zip with build_zip.py")
        with zipfile.ZipFile(zip_path) as archive:
            names = set(archive.namelist())
            for source in ADDON_DIR.glob("*.py"):
                arcname = f"moonfactory_blender/{source.name}"
                self.assertIn(arcname, names)
                self.assertEqual(archive.read(arcname),
                                 source.read_bytes())


if __name__ == "__main__":
    unittest.main()
