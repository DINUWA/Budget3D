import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import app


class AssetsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.outputs = self.root / "outputs"
        self.uploads = self.root / "uploads"
        self.outputs.mkdir()
        self.uploads.mkdir()
        self.client = TestClient(app.app)
        self.p_out = patch.object(app, "OUTPUTS_DIR", self.outputs)
        self.p_up = patch.object(app, "UPLOADS_DIR", self.uploads)
        self.p_jobs = patch.object(app, "JOBS", {})
        self.p_out.start()
        self.p_up.start()
        self.p_jobs.start()
        self.addCleanup(self.p_out.stop)
        self.addCleanup(self.p_up.stop)
        self.addCleanup(self.p_jobs.stop)
        self.addCleanup(self.temp.cleanup)

    def test_list_upload_download_and_delete_assets(self):
        (self.outputs / "abc123.glb").write_bytes(b"glTF")
        (self.outputs / "abc123.json").write_text(json.dumps({"engine": "trellis2", "resolution": 1024}), encoding="utf-8")
        (self.uploads / "abc123.png").write_bytes(b"PNGDATA")

        res = self.client.get("/api/assets")
        self.assertEqual(res.status_code, 200)
        assets = res.json()["assets"]
        self.assertEqual(len(assets), 2)
        mesh = next(a for a in assets if a["type"] == "mesh")
        self.assertEqual(mesh["engine"], "trellis2")
        self.assertEqual(mesh["input_image_url"], "/api/assets/file/uploads/abc123.png")

        file_res = self.client.get(mesh["url"])
        self.assertEqual(file_res.status_code, 200)
        self.assertEqual(file_res.content, b"glTF")

        up_res = self.client.post(
            "/api/assets/upload",
            files={"file": ("my_splat.ply", io.BytesIO(b"ply-bytes"), "application/octet-stream")},
        )
        self.assertEqual(up_res.status_code, 200)
        uploaded = up_res.json()["asset"]
        self.assertEqual(uploaded["type"], "splat")
        self.assertIn(uploaded["job_id"], app.JOBS)

        bad_ext = self.client.post(
            "/api/assets/upload",
            files={"file": ("script.exe", io.BytesIO(b"nope"), "application/octet-stream")},
        )
        self.assertEqual(bad_ext.status_code, 422)

        del_res = self.client.delete(f"/api/assets/{uploaded['scope']}/{uploaded['filename']}")
        self.assertEqual(del_res.status_code, 200)
        self.assertNotIn(uploaded["job_id"], app.JOBS)

    def test_image_generation_appears_in_asset_library(self):
        def generate(job, output):
            self.assertEqual((job.params["width"], job.params["height"]), (640, 384))
            self.assertEqual(job.params["seed"], 42)
            output.write_bytes(b"image PNG")
            output.with_suffix(".json").write_text(json.dumps({"engine": "ideogram"}), encoding="utf-8")
            job.status = "done"

        with patch.object(app.ideogram, "status", return_value={"ready": True, "magic_prompt": True}):
            with patch.object(app.ideogram, "start_job", side_effect=generate):
                response = self.client.post("/api/images/generate", data={
                    "prompt": "A clay fox", "width": 640, "height": 384, "seed": 42,
                })

        self.assertEqual(response.status_code, 200)
        job_id = response.json()["job_id"]
        job = self.client.get(f"/api/jobs/{job_id}").json()
        self.assertEqual(job["result_format"], "png")
        self.assertEqual(job["status"], "done")
        asset, = self.client.get("/api/assets").json()["assets"]
        self.assertEqual(asset["job_id"], job_id)
        self.assertEqual(asset["type"], "image")
        self.assertEqual(self.client.get(asset["url"]).content, b"image PNG")

    def test_rejects_invalid_scope_or_traversal(self):
        self.assertEqual(self.client.get("/api/assets/file/badscope/a.png").status_code, 404)
        self.assertIn(self.client.get("/api/assets/file/uploads/%2e%2e").status_code, (400, 404))
        with self.assertRaises(app.HTTPException) as ctx:
            app._safe_asset_path("uploads", "../secret.txt")
        self.assertEqual(ctx.exception.status_code, 400)
