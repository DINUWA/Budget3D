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
        self.projects = self.root / "projects"
        self.outputs.mkdir()
        self.uploads.mkdir()
        self.projects.mkdir()
        self.client = TestClient(app.app)
        self.p_out = patch.object(app, "OUTPUTS_DIR", self.outputs)
        self.p_up = patch.object(app, "UPLOADS_DIR", self.uploads)
        self.p_proj = patch.object(app, "PROJECTS_DIR", self.projects)
        self.p_jobs = patch.object(app, "JOBS", {})
        self.p_out.start()
        self.p_up.start()
        self.p_proj.start()
        self.p_jobs.start()
        self.addCleanup(self.p_out.stop)
        self.addCleanup(self.p_up.stop)
        self.addCleanup(self.p_proj.stop)
        self.addCleanup(self.p_jobs.stop)
        self.addCleanup(self.temp.cleanup)

    def test_list_upload_download_and_delete_assets(self):
        (self.outputs / "abc123.glb").write_bytes(b"glTF")
        (self.outputs / "abc123.json").write_text(json.dumps({"engine": "trellis2", "resolution": 1024}), encoding="utf-8")
        # Job input copy & cached preview should NOT appear as duplicate assets
        (self.uploads / "abc123.png").write_bytes(b"PNGDATA")
        (self.uploads / "abc123_front.png").write_bytes(b"PNGFRONT")
        (self.outputs / "abc123_input.png").write_bytes(b"PNGINPUT")
        (self.outputs / "abc123_preview.png").write_bytes(b"\x89PNG\r\n\x1a\nPREVIEW")
        # Standalone user upload SHOULD still appear
        (self.uploads / "my_ref_123456.png").write_bytes(b"USERPNG")

        res = self.client.get("/api/assets")
        self.assertEqual(res.status_code, 200)
        assets = res.json()["assets"]
        self.assertEqual(len(assets), 2)
        mesh = next(a for a in assets if a["type"] == "mesh")
        self.assertEqual(mesh["engine"], "trellis2")
        self.assertEqual(mesh["input_image_url"], "/api/assets/file/uploads/abc123.png")
        self.assertEqual(mesh["preview_url"], "/api/assets/file/outputs/abc123_preview.png")
        self.assertEqual(
            [a["filename"] for a in assets if a["type"] == "image"],
            ["my_ref_123456.png"],
        )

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

    def test_project_lifecycle_and_scoped_storage(self):
        # Create project with display name (including duplicate & Unicode name)
        r1 = self.client.post("/api/projects", json={"name": "Cyberpunk Sword"})
        self.assertEqual(r1.status_code, 200, r1.text)
        proj = r1.json()["project"]
        pid = proj["id"]
        self.assertEqual(proj["name"], "Cyberpunk Sword")
        self.assertTrue((self.projects / pid / "outputs").is_dir())
        self.assertTrue((self.projects / pid / "uploads").is_dir())

        r_dup = self.client.post("/api/projects", json={"name": "Cyberpunk Sword"})
        self.assertEqual(r_dup.status_code, 200)
        self.assertNotEqual(r_dup.json()["project"]["id"], pid)

        r_si = self.client.post("/api/projects", json={"name": "සිංහල ප්‍රොජෙක්ට්"})
        self.assertEqual(r_si.status_code, 200)
        self.assertEqual(r_si.json()["project"]["name"], "සිංහල ප්‍රොජෙක්ට්")
        self.assertTrue(r_si.json()["project"]["id"].startswith("project"))

        # Upload asset into project 1 only
        up = self.client.post(
            "/api/assets/upload",
            data={"project_id": pid},
            files={"file": ("ref.png", io.BytesIO(b"PNG1"), "image/png")},
        )
        self.assertEqual(up.status_code, 200, up.text)
        uploaded = up.json()["asset"]
        self.assertEqual(uploaded["project_id"], pid)
        self.assertIn(f"/api/projects/{pid}/assets/file/uploads/", uploaded["url"])
        self.assertTrue((self.projects / pid / "uploads" / uploaded["filename"]).is_file())
        self.assertEqual(list(self.uploads.iterdir()), [])

        # Project 1 sees it, project 2 does not, root does not
        self.assertEqual(len(self.client.get(f"/api/assets?project_id={pid}").json()["assets"]), 1)
        self.assertEqual(len(self.client.get(f"/api/assets?project_id={r_dup.json()['project']['id']}").json()["assets"]), 0)
        self.assertEqual(len(self.client.get("/api/assets").json()["assets"]), 0)

        # Generated image is saved inside the project folder
        def gen_img(job, output):
            self.assertEqual(output.parent, self.projects / pid / "outputs")
            output.write_bytes(b"GENPNG")
            output.with_suffix(".json").write_text(json.dumps({"engine": "ideogram"}), encoding="utf-8")
            job.status = "done"

        with patch.object(app.ideogram, "status", return_value={"ready": True, "magic_prompt": True}), \
             patch.object(app.ideogram, "start_job", side_effect=gen_img):
            gen_res = self.client.post(
                "/api/images/generate",
                data={"prompt": "shield", "width": 512, "height": 512, "project_id": pid},
            )
        self.assertEqual(gen_res.status_code, 200, gen_res.text)
        gen_id = gen_res.json()["job_id"]
        self.assertTrue((self.projects / pid / "outputs" / f"{gen_id}.png").is_file())

        # Rename project
        ren = self.client.patch(f"/api/projects/{pid}", json={"name": "Hero Sword v2"})
        self.assertEqual(ren.status_code, 200)
        self.assertEqual(ren.json()["project"]["name"], "Hero Sword v2")
        self.assertEqual(ren.json()["project"]["asset_count"], 2)

        # Restore jobs scans project folders too
        (self.projects / pid / "outputs" / "mesh1.glb").write_bytes(b"glTF")
        (self.projects / pid / "outputs" / "mesh1.json").write_text(
            json.dumps({"engine": "trellis2"}), encoding="utf-8"
        )
        app.JOBS.clear()
        app._restore_jobs()
        self.assertIn("mesh1", app.JOBS)
        self.assertEqual(app.JOBS["mesh1"].params.get("_project_id"), pid)

        # Traversal rejected
        self.assertIn(self.client.get("/api/assets?project_id=../bad").status_code, (400, 404))
        self.assertEqual(self.client.delete("/api/projects/..").status_code, 404)

        # Active job blocks project deletion
        active_job = app.pipeline_mod.Job(job_id="active1", params={"_project_id": pid})
        active_job.status = "sampling"
        app.JOBS["active1"] = active_job
        self.assertEqual(self.client.delete(f"/api/projects/{pid}").status_code, 409)

        # Delete succeeds once job is finished
        active_job.status = "done"
        self.assertEqual(self.client.delete(f"/api/projects/{pid}").status_code, 200)
        self.assertFalse((self.projects / pid).exists())

    def test_generate_and_refine_route_into_project_folder(self):
        pid = self.client.post("/api/projects", json={"name": "Props"}).json()["project"]["id"]
        with patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.gpu_mod, "triton_available", return_value=False), \
             patch.object(app.trellis, "status", return_value={"ready": True}), \
             patch.object(app.trellis, "start_job") as launch:
            resp = self.client.post(
                "/api/generate",
                data={"engine": "trellis2", "resolution": 1024, "texture_size": 1024, "project_id": pid},
                files={"image": ("chair.png", io.BytesIO(b"PNG"), "image/png")},
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        job = launch.call_args.args[0]
        self.assertEqual(job.params["_project_id"], pid)
        self.assertEqual(Path(job.params["_output_dir"]), self.projects / pid / "outputs")
        self.assertTrue(Path(job.params["image_path"]).is_relative_to(self.projects / pid / "uploads"))

        status_stub = {
            "ready": True, "runtime_ready": True, "models_ready": True,
            "available_stages": [512, 1024, 1536], "missing_weights": [],
            "bg_removal_ready": True, "helper_ready": True,
        }
        with patch.object(app.gpu_mod, "gpu_info", return_value={"available": True, "vram_gb": 12}), \
             patch.object(app.direct3d, "status", return_value=status_stub), \
             patch.object(app.direct3d, "start_job") as rlaunch:
            rresp = self.client.post(
                "/api/refine",
                data={"project_id": pid, "resolution": 1024},
                files={
                    "mesh": ("coarse.glb", io.BytesIO(b"glTF"), "model/gltf-binary"),
                    "image": ("ref.png", io.BytesIO(b"PNG"), "image/png"),
                },
            )
        self.assertEqual(rresp.status_code, 200, rresp.text)
        rjob = rlaunch.call_args.args[0]
        self.assertEqual(Path(rjob.params["_output_dir"]), self.projects / pid / "outputs")
        self.assertTrue(Path(rjob.params["coarse_mesh_path"]).is_relative_to(self.projects / pid / "uploads"))
        self.assertTrue(Path(rjob.params["image_path"]).is_relative_to(self.projects / pid / "uploads"))

        # Empty/invalid project name rejected
        self.assertEqual(self.client.post("/api/projects", json={"name": "   "}).status_code, 422)

    def test_thumbnail_upload_and_grey_clay_saved_in_project(self):
        pid = self.client.post("/api/projects", json={"name": "FBI"}).json()["project"]["id"]
        mesh_path = self.projects / pid / "outputs" / "m1.glb"
        mesh_path.write_bytes(b"glTF")
        mesh_path.with_suffix(".json").write_text(json.dumps({"engine": "vecshape"}), encoding="utf-8")

        # Reject non-PNG thumbnail
        bad = self.client.post(
            f"/api/projects/{pid}/assets/outputs/m1.glb/thumbnail",
            files={"file": ("preview.png", io.BytesIO(b"not-a-png"), "image/png")},
        )
        self.assertEqual(bad.status_code, 422)

        # Accept valid PNG thumbnail and expose via preview_url without creating a duplicate asset
        png_bytes = b"\x89PNG\r\n\x1a\nFAKEPNG"
        ok = self.client.post(
            f"/api/projects/{pid}/assets/outputs/m1.glb/thumbnail",
            files={"file": ("preview.png", io.BytesIO(png_bytes), "image/png")},
        )
        self.assertEqual(ok.status_code, 200, ok.text)
        preview_url = ok.json()["preview_url"]
        self.assertEqual(preview_url, f"/api/projects/{pid}/assets/file/outputs/m1_preview.png")
        assets = self.client.get(f"/api/assets?project_id={pid}").json()["assets"]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0]["preview_url"], preview_url)
        self.assertEqual(self.client.get(preview_url).content, png_bytes)

        # Deleting mesh removes its cached preview too
        self.assertEqual(self.client.delete(f"/api/projects/{pid}/assets/outputs/m1.glb").status_code, 200)
        self.assertFalse((self.projects / pid / "outputs" / "m1_preview.png").exists())

        # Grey clay generated inside a project persists in the project Asset Library
        def fake_clay(job, output):
            self.assertEqual(output.parent, self.projects / pid / "outputs")
            self.assertTrue(job.params.get("_save_asset"))
            output.write_bytes(png_bytes)
            output.with_suffix(".json").write_text(
                json.dumps({"engine": "ideogram", "kind": "grey_clay"}), encoding="utf-8"
            )
            job.output_path = output
            job.status = "done"

        with patch.object(app.ideogram, "status", return_value={"ready": True, "magic_prompt": True}), \
             patch.object(app.ideogram, "start_job", side_effect=fake_clay):
            start_res = self.client.post(
                "/api/refine/generate-clay/start",
                data={"prompt": "clay version", "magic_prompt": "false", "project_id": pid},
                files={"image": ("color.png", io.BytesIO(png_bytes), "image/png")},
            )
        self.assertEqual(start_res.status_code, 200, start_res.text)
        clay_id = start_res.json()["job_id"]
        dl_res = self.client.get(f"/api/refine/generate-clay/{clay_id}/result")
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res.content, png_bytes)
        clay_path = self.projects / pid / "outputs" / f"{clay_id}.png"
        self.assertTrue(clay_path.is_file())
        assets_after = self.client.get(f"/api/assets?project_id={pid}").json()["assets"]
        self.assertEqual(len(assets_after), 1)
        self.assertEqual(assets_after[0]["type"], "image")
        self.assertEqual(assets_after[0]["engine"], "grey_clay")
