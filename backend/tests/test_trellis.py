import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import app
from pipeline import Job
from trellis import worker_failure


class TrellisApiTests(unittest.TestCase):
    def test_native_crash_exit_is_not_hidden_by_info_logs(self):
        for code in (3221225477, -1073741819):
            error = worker_failure(code, ["INFO: loaded completely"], "test.log")
            self.assertIn("0xC0000005", error)
            self.assertIn("native access violation", error)
            self.assertIn("test.log", error)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.client = TestClient(app.app)
        self.jobs = patch.object(app, "JOBS", {})
        self.jobs.start()
        self.addCleanup(self.jobs.stop)
        self.addCleanup(self.temp.cleanup)

    def generate(self, **values):
        data = {"engine": "trellis2", "resolution": 1024, "texture_size": 1024,
                "offload": "true", "seed": 42, **values}
        with patch.object(app, "UPLOADS_DIR", self.root), \
             patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.gpu_mod, "triton_available", return_value=False), \
             patch.object(app.trellis, "status", return_value={"ready": True}), \
             patch.object(app.trellis, "start_job") as launch:
            field = "front" if data["engine"] == "pixal3d_multiview" else "image"
            response = self.client.post("/api/generate", data=data,
                                        files={field: ("test.png", io.BytesIO(b"image"), "image/png")})
            return response, launch

    def test_custom_mesh_targets(self):
        with patch.object(app.trellis, "engine_status", return_value={"ready": True}):
            for engine in ("trellis2", "pixal3d", "pixal3d_multiview", "vecshape"):
                for target in (0, 1000000, 5000000):
                    with self.subTest(engine=engine, target=target):
                        response, launch = self.generate(engine=engine, target_faces=target,
                                                         simplify=bool(target), clean_surface=True)
                        self.assertEqual(response.status_code, 200, response.text)
                        params = launch.call_args.args[0].params
                        self.assertEqual(params["target_faces"], target)
                        if engine != "vecshape":
                            self.assertEqual(params["clean_surface"], bool(target))
                response, launch = self.generate(engine=engine, target_faces=999, simplify=True)
                self.assertEqual(response.status_code, 422)
                launch.assert_not_called()

    def test_vecshape_job(self):
        with patch.object(app.trellis, "engine_status", return_value={"ready": True}):
            response, launch = self.generate(engine="vecshape", latents=2048, steps=30,
                                             guidance=5, offload="false")
        self.assertEqual(response.status_code, 200, response.text)
        job = launch.call_args.args[0]
        self.assertEqual(job.snapshot()["result_format"], "glb")
        self.assertTrue(job.params["offload"])
        self.assertEqual(job.params["target_faces"], 0)
        self.assertNotIn("texture_size", job.params)

    def test_vecshape_invalid_settings(self):
        for opts in (dict(latents=1024), dict(guidance=16), dict(simplify="true", target_faces=9000)):
            response, launch = self.generate(engine="vecshape", **opts)
            self.assertEqual(response.status_code, 422)
            launch.assert_not_called()

    def test_requested_settings_and_worker_routing(self):
        response, launch = self.generate()
        self.assertEqual(response.status_code, 200, response.text)
        job = launch.call_args.args[0]
        self.assertEqual(job.params["resolution"], 1024)
        self.assertEqual(job.params["texture_size"], 1024)
        self.assertTrue(job.params["offload"])
        self.assertTrue(job.params["smooth_normals"])
        self.assertTrue(job.params["clean_surface"])
        self.assertEqual(job.params["target_faces"], 200000)
        self.assertEqual(job.snapshot()["result_format"], "glb")
        self.assertNotIn("image_path", job.snapshot()["settings"])

    def test_bad_resolution_cannot_start_worker(self):
        response, launch = self.generate(resolution=2048)
        self.assertEqual(response.status_code, 422)
        launch.assert_not_called()

    def test_high_detail_options_reach_worker(self):
        response, launch = self.generate(texture_size=4096, target_faces=500000,
                                         steps=24, smooth_normals="false", clean_surface="false")
        self.assertEqual(response.status_code, 200, response.text)
        params = launch.call_args.args[0].params
        self.assertEqual(params["target_faces"], 500000)
        self.assertEqual(params["texture_size"], 4096)
        self.assertEqual(params["steps"], 24)
        self.assertFalse(params["smooth_normals"])
        self.assertFalse(params["clean_surface"])

    def test_mesh_download_and_restart_restore(self):
        result = self.root / "example.glb"
        result.write_bytes(b"glTF-test")
        result.with_suffix(".json").write_text(json.dumps({"engine": "trellis2", "resolution": 1024}))
        with patch.object(app, "OUTPUTS_DIR", self.root):
            app._restore_jobs()
        self.assertEqual(self.client.get("/api/results/example.glb").content, b"glTF-test")
        self.assertEqual(self.client.get("/api/results/example.ply").status_code, 404)
        response = self.client.post("/api/exports", json={"job_id": "example"})
        self.assertEqual(response.status_code, 400)

    def test_pixal3d_single_view_and_remove_bg_routing(self):
        with patch.object(app, "UPLOADS_DIR", self.root), \
             patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.gpu_mod, "triton_available", return_value=False), \
             patch.object(app.trellis, "engine_status", return_value={"ready": True, "bg_removal_ready": True}), \
             patch.object(app.trellis, "start_job") as launch:
            response = self.client.post(
                "/api/generate",
                data={"engine": "pixal3d", "resolution": 1536, "texture_size": 2048,
                      "fov": 45.0, "remove_bg": "true", "seed": 7},
                files={"image": ("obj.png", io.BytesIO(b"png"), "image/png")},
            )
        self.assertEqual(response.status_code, 200, response.text)
        job = launch.call_args.args[0]
        self.assertEqual(job.params["engine"], "pixal3d")
        self.assertEqual(job.params["resolution"], 1536)
        self.assertEqual(job.params["fov"], 45.0)
        self.assertTrue(job.params["remove_bg"])
        self.assertEqual(job.snapshot()["result_format"], "glb")

    def test_trellis2_rejects_1536_resolution(self):
        response, launch = self.generate(resolution=1536)
        self.assertEqual(response.status_code, 422)
        launch.assert_not_called()

    def test_pixal3d_multiview_partial_and_empty_validation(self):
        with patch.object(app, "UPLOADS_DIR", self.root), \
             patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.gpu_mod, "triton_available", return_value=False), \
             patch.object(app.trellis, "engine_status", return_value={"ready": True, "bg_removal_ready": True}), \
             patch.object(app.trellis, "start_job") as launch:
            empty = self.client.post("/api/generate", data={"engine": "pixal3d_multiview"})
            self.assertEqual(empty.status_code, 422)
            launch.assert_not_called()

            partial = self.client.post(
                "/api/generate",
                data={"engine": "pixal3d_multiview", "resolution": 1024, "fov": 20.0, "remove_bg": "false"},
                files=[
                    ("front", ("f.png", io.BytesIO(b"front"), "image/png")),
                    ("back", ("b.png", io.BytesIO(b"back"), "image/png")),
                ],
            )
        self.assertEqual(partial.status_code, 200, partial.text)
        job = launch.call_args.args[0]
        self.assertEqual(job.params["views"], ["front", "back"])
        self.assertEqual(set(job.params["view_paths"].keys()), {"front", "back"})
        self.assertNotIn("view_paths", job.snapshot()["settings"])
        self.assertEqual(job.snapshot()["result_format"], "glb")

    def test_pixal3d_restore_and_download(self):
        result = self.root / "pixal_item.glb"
        result.write_bytes(b"glTF-pixal")
        result.with_suffix(".json").write_text(json.dumps({"engine": "pixal3d_multiview", "resolution": 1024}))
        with patch.object(app, "OUTPUTS_DIR", self.root):
            app._restore_jobs()
        self.assertEqual(self.client.get("/api/results/pixal_item.glb").content, b"glTF-pixal")
        self.assertEqual(self.client.post("/api/exports", json={"job_id": "pixal_item"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
