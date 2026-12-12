"""Numerical, asset packaging and API lifecycle regressions (unittest)."""
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import zipfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class GeometryTests(unittest.TestCase):
    def test_camera_projection_and_occlusion(self):
        from mesh_export import cameras
        from texture_bake import mesh_depth, project_samples
        import open3d as o3d
        center = np.array([.2, -.1, .3])
        view = cameras(center, 1, 24, 64)[5]
        p = view["extrinsic"][:3,:3] @ center + view["extrinsic"][:3,3]
        self.assertAlmostEqual(p[0], 0, places=5)
        self.assertAlmostEqual(p[1], 0, places=5)
        self.assertGreater(p[2], 0)
        sphere = o3d.geometry.TriangleMesh.create_sphere(radius=.5, resolution=24)
        sphere.translate(center)
        scene = o3d.t.geometry.RaycastingScene()
        scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(sphere))
        depth = mesh_depth(scene, view)
        direction = view["position"] - center; direction /= np.linalg.norm(direction)
        points = np.array([center + .5*direction, center - .5*direction])
        # Both normals face the camera deliberately: occlusion alone must reject the rear.
        normals = np.array([direction, direction])
        images = {"rgb": np.full((64,64,3), .5, dtype=np.float32),
                  "alpha": np.ones((64,64), dtype=np.float32), "depth": depth}
        color, weights = project_samples(points, normals, view, images, depth, 1.)
        self.assertGreater(weights[0], .9)
        self.assertEqual(weights[1], 0)
        self.assertTrue(np.isfinite(color).all())

    def test_renderer_uses_anisotropic_covariance_and_normalized_depth(self):
        import torch
        from types import SimpleNamespace
        from splat_render import Splats, render
        def gaussian(rotation):
            return Splats(SimpleNamespace(xyz=torch.zeros(1,3),
                features_dc=torch.zeros(1,1,3), opacity=torch.tensor([[.8]]),
                scaling=torch.tensor([[.3,.03,.03]]), rotation=torch.tensor([rotation])))
        rgb, alpha, depth, std = render(gaussian([1.,0,0,0]), [0,0,2], 40, size=64)
        y, x = torch.meshgrid(torch.arange(64), torch.arange(64), indexing="ij")
        xvar = ((x-31.5)**2*alpha).sum(); yvar = ((y-31.5)**2*alpha).sum()
        self.assertGreater(float(xvar/yvar), 5)
        mask = alpha > .01
        self.assertTrue(torch.allclose(depth[mask], torch.full_like(depth[mask], 2), atol=1e-5))
        self.assertLess(float(std[mask].max()), .002)
        self.assertTrue(torch.allclose(rgb[...,0], alpha*.5, atol=1e-5))
        q = 2**-.5
        _, rotated, _, _ = render(gaussian([q,0,0,q]), [0,0,2], 40, size=64)
        self.assertGreater(float(((y-31.5)**2*rotated).sum()/((x-31.5)**2*rotated).sum()), 5)

    def test_ply_validation_rejects_point_cloud(self):
        from plyfile import PlyData, PlyElement
        from mesh_export import read_gaussians
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"points.ply"
            PlyData([PlyElement.describe(np.zeros(20, dtype=[("x","f4"),("y","f4"),("z","f4")]), "vertex")]).write(path)
            with self.assertRaisesRegex(ValueError, "Missing Gaussian"):
                read_gaussians(path, device="cpu")

    def test_uv_texture_roundtrips_in_both_formats(self):
        import trimesh
        from PIL import Image
        from texture_bake import write_asset
        image = np.array([[[255,0,0],[0,255,0]],[[0,0,255],[255,255,0]]], dtype=np.uint8)
        material = trimesh.visual.material.PBRMaterial(baseColorTexture=Image.fromarray(image))
        asset = trimesh.Trimesh(vertices=[[0,0,0],[1,0,0],[0,1,0]], faces=[[0,1,2]],
            visual=trimesh.visual.texture.TextureVisuals(uv=[[0,0],[1,0],[0,1]], material=material), process=False)
        with tempfile.TemporaryDirectory() as temp:
            glb, obj = Path(temp)/"mesh.glb", Path(temp)/"mesh.zip"
            write_asset(asset, glb); write_asset(asset, obj)
            loaded = trimesh.load(glb, force="mesh", process=False)
            self.assertEqual(loaded.visual.kind, "texture")
            np.testing.assert_allclose(loaded.visual.uv, asset.visual.uv)
            np.testing.assert_array_equal(np.array(loaded.visual.material.baseColorTexture), image)
            with zipfile.ZipFile(obj) as package:
                self.assertEqual(set(package.namelist()), {"model.obj","material.mtl","texture.png"})
                self.assertIn("map_Kd texture.png", package.read("material.mtl").decode())
                np.testing.assert_array_equal(np.array(Image.open(io.BytesIO(package.read("texture.png")))), image)


class ApiTests(unittest.TestCase):
    def test_queue_cancel_validation_and_no_legacy_cache(self):
        from fastapi.testclient import TestClient
        import app
        import pipeline
        from export_jobs import ExportManager
        with tempfile.TemporaryDirectory() as temp:
            old_exports, old_jobs = app.EXPORTS, app.JOBS
            app.EXPORTS = ExportManager(Path(temp)/"exports")
            source = Path(temp)/"source.ply"; source.write_bytes(b"test source")
            job = pipeline.Job("test", {}); job.status = "done"; job.output_path = source
            app.JOBS = {"test":job}
            # Hold the GPU queue: API operations must stay responsive without spawning work.
            pipeline.GPU_LOCK.acquire()
            try:
                with TestClient(app.app) as client:
                    data = {"job_id":"test", "quality":"draft", "texture_size":1024, "format":"obj", "target_faces":10000}
                    result = client.post("/api/exports", json=data)
                    self.assertEqual(result.status_code, 200)
                    key = result.json()["export_id"]
                    self.assertEqual(client.post("/api/exports", json=data).json()["export_id"], key)
                    self.assertEqual(client.get(f"/api/exports/{key}").json()["status"], "queued")
                    self.assertEqual(client.get(f"/api/exports/{key}/download").status_code, 409)
                    self.assertEqual(client.delete(f"/api/exports/{key}").json()["status"], "cancelled")
                    self.assertEqual(client.post("/api/exports", json={**data,"quality":"sugar"}).status_code, 422)
                    self.assertEqual(client.post("/api/exports", json={**data,"target_faces":999999}).status_code, 422)
                    self.assertEqual(client.post("/api/exports", json={**data,"job_id":"unknown"}).status_code, 404)
                    self.assertEqual(client.get("/api/results/test.glb").status_code, 410)
                    self.assertEqual(client.get("/api/exports/unknown").status_code, 404)
                time.sleep(.3)  # allow the cancelled queue waiter to finish
            finally:
                pipeline.GPU_LOCK.release()
                app.EXPORTS, app.JOBS = old_exports, old_jobs


if __name__ == "__main__":
    unittest.main()
