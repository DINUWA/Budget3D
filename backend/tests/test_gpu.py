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
        for native, preset in [(True, "high"), (False, None)]:
            active = dict(name="NVIDIA", vram_gb=11, native_bf16=native)
            with patch.object(gpu, "adapters", return_value=[dict(name="AMD")]), \
                    patch.object(gpu, "runtime_probe", return_value=active):
                result = gpu.gpu_info()
                self.assertEqual(result["name"], "NVIDIA")
                self.assertEqual(len(result["adapters"]), 2)
                self.assertEqual(result["recommended_preset"], preset)
