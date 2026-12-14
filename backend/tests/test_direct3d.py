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
import direct3d


class Direct3DApiTests(unittest.TestCase):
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

    def _post_refine(self, mesh_name="coarse.glb", img_name="ref.png", **values):
        data = {
            "resolution": 1536,
            "stage_mode": "single_stage",
            "steps": 8,
            "guidance": 4.0,
            "guidance_mode": "cfg",
            "accel_mode": "lossless",
            "max_tokens": 150000,
            "target_faces": 500000,
            "seed": 42,
            "sharp_edges": "false",
            "clean_coarse": "false",
            "smooth_normals": "true",
            "remove_bg": "true",
            **values,
        }
        status_stub = {
            "ready": True,
            "runtime_ready": True,
            "models_ready": True,
            "available_stages": [512, 1024, 1536],
            "missing_weights": [],
            "bg_removal_ready": True,
            "helper_ready": True,
        }
        with patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.direct3d, "status", return_value=status_stub), \
             patch.object(app.direct3d, "start_job") as launch:
            resp = self.client.post(
                "/api/refine",
                data=data,
                files={
                    "mesh": (mesh_name, io.BytesIO(b"glTF-coarse"), "model/gltf-binary"),
                    "image": (img_name, io.BytesIO(b"PNGDATA"), "image/png"),
                },
            )
            return resp, launch

    def test_refine_routes_params_and_saves_inputs(self):
        resp, launch = self._post_refine(
            resolution=1536,
            stage_mode="cascade",
            steps=16,
            guidance_mode="fdg",
            accel_mode="fast",
            sharp_edges="true",
            clean_coarse="true",
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        job = launch.call_args.args[0]
        self.assertEqual(job.params["engine"], "direct3d_v3")
        self.assertEqual(job.params["resolution"], 1536)
        self.assertEqual(job.params["stage_mode"], "cascade")
        self.assertEqual(job.params["steps"], 16)
        self.assertEqual(job.params["guidance_mode"], "fdg")
        self.assertEqual(job.params["accel_mode"], "fast")
        self.assertTrue(job.params["sharp_edges"])
        self.assertTrue(job.params["clean_coarse"])
        self.assertEqual(job.snapshot()["result_format"], "glb")
        self.assertTrue(Path(job.params["coarse_mesh_path"]).is_file())
        self.assertTrue(Path(job.params["image_path"]).is_file())

    def test_refine_rejects_bad_resolution_and_bad_mesh_extension(self):
        bad_res, launch = self._post_refine(resolution=2048)
        self.assertEqual(bad_res.status_code, 422)
        launch.assert_not_called()

        bad_ext, launch2 = self._post_refine(mesh_name="notes.txt")
        self.assertEqual(bad_ext.status_code, 422)
        launch2.assert_not_called()

    def test_refine_rejects_missing_stage_weights(self):
        with patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(
                 app.direct3d,
                 "status",
                 return_value={"ready": True, "available_stages": [1536]},
             ), \
             patch.object(app.direct3d, "start_job") as launch:
            resp = self.client.post(
                "/api/refine",
                data={"resolution": 1536, "stage_mode": "cascade"},
                files={
                    "mesh": ("coarse.glb", io.BytesIO(b"glTF"), "model/gltf-binary"),
                    "image": ("ref.png", io.BytesIO(b"PNG"), "image/png"),
                },
            )
        self.assertEqual(resp.status_code, 503)
        launch.assert_not_called()

    def test_restore_and_download_refined_glb(self):
        result = self.outputs / "d3d001.glb"
        result.write_bytes(b"glTF-refined")
        result.with_suffix(".json").write_text(
            json.dumps({"engine": "direct3d_v3", "resolution": 1536}),
            encoding="utf-8",
        )
        app._restore_jobs()
        self.assertEqual(self.client.get("/api/results/d3d001.glb").content, b"glTF-refined")
        self.assertEqual(self.client.post("/api/exports", json={"job_id": "d3d001"}).status_code, 400)

    def test_refine_accepts_color_and_clay_images(self):
        status_stub = {
            "ready": True,
            "runtime_ready": True,
            "models_ready": True,
            "available_stages": [512, 1024, 1536],
            "missing_weights": [],
            "bg_removal_ready": True,
            "helper_ready": True,
        }
        with patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.direct3d, "status", return_value=status_stub), \
             patch.object(app.direct3d, "start_job") as launch:
            resp = self.client.post(
                "/api/refine",
                data={"resolution": 1536, "stage_mode": "single_stage"},
                files={
                    "mesh": ("coarse.glb", io.BytesIO(b"glTF"), "model/gltf-binary"),
                    "color_image": ("color.png", io.BytesIO(b"COLORPNG"), "image/png"),
                    "clay_image": ("clay.png", io.BytesIO(b"CLAYPNG"), "image/png"),
                },
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            job = launch.call_args.args[0]
            self.assertTrue(job.params["has_color_image"])
            self.assertTrue(job.params["has_clay_image"])
            self.assertEqual(job.params["refinement_image_source"], "clay")
            self.assertIn("_clay", job.params["image_path"])
            self.assertTrue(Path(job.params["color_image_path"]).is_file())
            self.assertTrue(Path(job.params["clay_image_path"]).is_file())

            no_img = self.client.post(
                "/api/refine",
                data={"resolution": 1536},
                files={"mesh": ("coarse.glb", io.BytesIO(b"glTF"), "model/gltf-binary")},
            )
            self.assertEqual(no_img.status_code, 422)

    def test_health_and_models_expose_direct3d_v3(self):
        with patch.object(app.ideogram, "status", return_value={"ready": False, "error": "Missing weights"}):
            health = self.client.get("/api/health").json()
            self.assertIn("direct3d_v3", health["engines"])
            self.assertFalse(health["engines"]["image_edit"]["ready"])
            self.assertIn("graphite-gray digital master", health["engines"]["image_edit"]["prompt"])
            clay_resp = self.client.post(
                "/api/refine/generate-clay",
                files={"image": ("color.png", io.BytesIO(b"PNG"), "image/png")},
            )
            self.assertEqual(clay_resp.status_code, 503)
        models = self.client.get("/api/models").json()["models"]
        self.assertTrue(any(m["id"] == "direct3d_v3" for m in models))

    def test_grey_clay_returns_the_edit_and_removes_temporary_input(self):
        def generate(job, output):
            self.assertEqual(job.params["engine"], "ideogram")
            self.assertTrue(job.params["magic_prompt"])
            self.assertEqual(job.params["prompt"], direct3d.GREY_CLAY_PROMPT)
            self.assertEqual(Path(job.params["_image_path"]).read_bytes(), b"color PNG")
            output.write_bytes(b"clay PNG")
            job.status = "done"

        with patch.object(app.ideogram, "status", return_value={"ready": True, "magic_prompt": True}):
            with patch.object(app.ideogram, "run", side_effect=generate):
                response = self.client.post(
                    "/api/refine/generate-clay",
                    data={"magic_prompt": "true"},
                    files={"image": ("color.png", io.BytesIO(b"color PNG"), "image/png")},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertEqual(response.content, b"clay PNG")
        self.assertEqual(list(self.outputs.iterdir()), [])
        self.assertEqual(app.JOBS, {})

    def test_async_grey_clay_job_returns_result_and_cleans_up(self):
        def start(job, output):
            output.write_bytes(b"async clay PNG")
            job.output_path = output
            job.progress = 1.0
            job.status = "done"

        with patch.object(app.ideogram, "status", return_value={"ready": True, "magic_prompt": True}):
            with patch.object(app.ideogram, "start_job", side_effect=start):
                started = self.client.post(
                    "/api/refine/generate-clay/start",
                    data={"magic_prompt": "false"},
                    files={"image": ("color.png", io.BytesIO(b"color PNG"), "image/png")},
                )

        self.assertEqual(started.status_code, 200, started.text)
        job_id = started.json()["job_id"]
        status = self.client.get(f"/api/jobs/{job_id}").json()
        self.assertEqual(status["status"], "done")
        self.assertEqual(status["result_format"], "png")

        result = self.client.get(f"/api/refine/generate-clay/{job_id}/result")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["content-type"], "image/png")
        self.assertEqual(result.content, b"async clay PNG")
        self.assertEqual(list(self.outputs.iterdir()), [])
        self.assertEqual(app.JOBS, {})

    def test_status_reports_missing_when_paths_absent(self):
        missing = self.root / "missing_d3d"
        with patch.dict("os.environ", {"BUDGET3D_DIRECT3D_DIR": str(missing), "BUDGET3D_DIRECT3D_MODELS": str(missing / "models")}):
            st = direct3d.status()
        self.assertFalse(st["ready"])
        self.assertFalse(st["runtime_ready"])
        self.assertFalse(st["models_ready"])
