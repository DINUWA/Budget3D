import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gpu
import app
from fastapi.testclient import TestClient


class GpuTests(unittest.TestCase):
    def test_inventory_without_cuda_keeps_api_online(self):
        for name in ("AMD Radeon 740M", "NVIDIA GeForce GTX 1080"):
            with patch.object(gpu, "adapters", return_value=[dict(name=name, vendor=gpu.vendor(name))]), \
                    patch.object(gpu, "runtime_probe", return_value=None):
                response = TestClient(app.app).get("/api/gpu")
                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.json()["available"])
                self.assertEqual(response.json()["name"], name)
                self.assertIsNone(response.json()["recommended_preset"])

    def test_kernel_failure(self):
        with patch.object(gpu, "adapters", return_value=[]), \
                patch.object(gpu, "runtime_probe", side_effect=RuntimeError("kernel")):
            self.assertFalse(gpu.gpu_info()["available"])

    def test_mixed_adapters_and_legacy_precision(self):
        for native, preset in [(True, "high"), (False, "low")]:
            active = dict(name="NVIDIA", vram_gb=11, native_bf16=native)
            with patch.object(gpu, "adapters", return_value=[dict(name="AMD")]), \
                    patch.object(gpu, "runtime_probe", return_value=active):
                result = gpu.gpu_info()
                self.assertEqual(result["name"], "NVIDIA")
                self.assertEqual(len(result["adapters"]), 2)
                self.assertEqual(result["recommended_preset"], preset)

    def test_external_rocm_only_routes_idol(self):
        from runtime_policy import engine_plans
        plans = engine_plans(dict(available=True, runtime="ROCm", external=True,
                                  native_bf16=False, vram_gb=16))
        self.assertTrue(plans["budget3d"]["enabled"])
        self.assertTrue(plans["budget3d"]["sequential"])
        self.assertEqual(plans["budget3d"]["precision"], "fp32")
        for key in ("trellis2", "direct3d_v3", "pixal3d", "pixal3d_multiview"):
            self.assertFalse(plans[key]["enabled"])

    def test_legacy_and_vram(self):
        from runtime_policy import engine_plans
        g = dict(available=True, runtime="CUDA", native_bf16=False, vram_gb=8)
        self.assertTrue(engine_plans(g)["budget3d"]["experimental"])
        self.assertFalse(engine_plans(g)["trellis2"]["enabled"])
        self.assertFalse(engine_plans(dict(g, vram_gb=3))["budget3d"]["enabled"])
        plans = engine_plans(dict(g, native_bf16=True))
        self.assertTrue(plans["trellis2"]["force_offload"])
        self.assertTrue(plans["budget3d"]["sequential"])

    def test_api_routes_legacy_gpu(self):
        from tempfile import TemporaryDirectory
        client = TestClient(app.app)
        g = dict(available=True, runtime="CUDA", native_bf16=False, vram_gb=5.9)
        with TemporaryDirectory() as tmp, patch.object(gpu, "gpu_info", return_value=g), \
                patch.object(app, "UPLOADS_DIR", Path(tmp)), patch.object(app, "JOBS", {}), \
                patch.object(app.pipeline_mod, "start_job") as start:
            result = client.post("/api/generate", data={"quality": "low", "fast": "true"},
                                 files={"image": ("a.png", b"fixture", "image/png")})
            self.assertEqual(result.status_code, 200, result.text)
            params = start.call_args.args[0].params
            self.assertTrue(params["sequential"])
            self.assertFalse(params["fast"])
            self.assertEqual(params["precision"], "fp32")
            result = client.post("/api/generate", data={"engine": "trellis2"})
            self.assertEqual(result.status_code, 503)

    def test_amd_probe_requires_hip_and_working_runtime(self):
        import json
        import os
        import runtime_policy as policy
        from types import SimpleNamespace
        self.addCleanup(policy.select_runtime.cache_clear)
        env = {"BUDGET3D_ROCM_PYTHON": sys.executable, "BUDGET3D_CUDA_PYTHON": ""}
        with patch.dict(os.environ, env), patch.object(policy, "probe", return_value=None), \
                patch.object(policy.subprocess, "run") as run:
            for runtime in ("CUDA", "ROCm"):
                policy.select_runtime.cache_clear()
                run.return_value = SimpleNamespace(stdout=json.dumps(dict(runtime=runtime, device_index=1,
                                                                   name="Radeon RX 9070", vram_gb=16,
                                                                   native_bf16=False)))
                result, path = policy.select_runtime()
                if runtime == "CUDA":
                    self.assertIsNone(result)
                else:
                    self.assertTrue(result["external"])
                    self.assertEqual(path, sys.executable)

    def test_builtin_runtime_wins(self):
        import runtime_policy as policy
        self.addCleanup(policy.select_runtime.cache_clear)
        policy.select_runtime.cache_clear()
        with patch.object(policy, "probe", return_value={"runtime": "CUDA"}), \
                patch.object(policy.subprocess, "run") as run:
            self.assertEqual(policy.select_runtime(), ({"runtime": "CUDA"}, None))
            run.assert_not_called()

    def test_six_gb_cuda_low_only(self):
        from runtime_policy import engine_plans
        for native in (True, False):
            g = dict(available=True, runtime="CUDA", native_bf16=native, vram_gb=5.9)
            plan = engine_plans(g)["budget3d"]
            self.assertTrue(plan["enabled"] and plan["experimental"] and plan["sequential"])
            self.assertFalse(engine_plans(dict(g, vram_gb=3))["budget3d"]["enabled"])
            self.assertFalse(engine_plans(dict(g, runtime="ROCm"))["budget3d"]["enabled"])
        self.assertEqual(gpu.recommend_preset(5.9), "low")
        self.assertFalse(gpu.can_run(5.9, "medium"))
        self.assertEqual(gpu.recommend_preset(4), "low")
        self.assertTrue(engine_plans(dict(g, vram_gb=3.9))["budget3d"]["cpu_encoder"])
        self.assertFalse(engine_plans(g)["budget3d"]["cpu_encoder"])
