import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import json

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gpu_trial as trial
import numpy  # Load before patching sys.modules to avoid reinitializing NumPy.
import plyfile


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.card = dict(available=True, runtime="CUDA", name="NVIDIA GeForce RTX 5070",
                         engines={"budget3d": {"enabled": True}})

    def test_fallback_is_not_radeon(self):
        self.assertEqual(trial.assess(self.card, "radeon"), "expected_rocm")
        self.assertEqual(trial.assess(dict(self.card, runtime="ROCm", name="Radeon RX 9070"), "radeon"), "ready")

    def test_gtx_only(self):
        self.assertEqual(trial.assess(self.card, "gtx"), "expected_gtx")
        self.assertEqual(trial.assess(dict(self.card, name="NVIDIA GeForce GTX 1080"), "gtx"), "ready")

    def test_disabled(self):
        self.assertEqual(trial.assess({"available": False}, "auto"), "runtime_unavailable")
        self.card["engines"]["budget3d"]["enabled"] = False
        self.assertEqual(trial.assess(self.card, "auto"), "idol_disabled")

    def test_probe_only_and_no_private_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "backend").mkdir()
            (root / "backend/runtime_policy.py").touch()
            output = root / "report"
            info = dict(self.card, model_directory="secret", adapters=[dict(name="GPU", path="secret")])
            args = ["trial", "--target", "auto", "--studio", folder, "--output", str(output)]
            with patch.object(sys, "argv", args), patch.dict(sys.modules, gpu=SimpleNamespace(gpu_info=lambda: info)), \
                    patch.dict(trial.os.environ), patch.object(sys, "path", sys.path.copy()):
                self.assertEqual(trial.main(), 0)
                data = (output / "gpu.json").read_text()
                self.assertNotIn("secret", data)
                self.assertEqual(json.loads(data)["generation"], "not_run")
                with self.assertRaises(FileExistsError):
                    trial.main()

    def test_generation_requires_valid_result(self):
        plan = self.card["engines"]["budget3d"]
        plan.update(precision="fp32", cpu_encoder=True, sequential=True)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "backend").mkdir()
            (root / "idol").mkdir()
            for item in ("backend/runtime_policy.py", "idol/config.json", "turbo", "input.png"):
                (root / item).touch()
            args = SimpleNamespace(studio=root, output=root, target="auto", models=root, image=root / "input.png")
            gpu = SimpleNamespace(gpu_info=lambda: self.card, PRESETS={"low": {"budget": 0.4}})
            job = SimpleNamespace(status="done", params={"budget": 0.4}, output_path=root / "out.ply")
            pipeline = SimpleNamespace(CKPT={"turbo": root / "turbo"}, WEIGHTS_DIR=root,
                                       Job=lambda name, params: job, _run=lambda job: None)
            with patch.dict(sys.modules, gpu=gpu, pipeline=pipeline), patch.dict(trial.os.environ), \
                    patch.object(sys, "path", sys.path.copy()):
                self.assertEqual(trial.run(args, {}), "invalid_ply")
                job.output_path.write_bytes(b"mocked PLY")
                report = {}
                with patch.object(trial, "inspect_ply", return_value=123):
                    self.assertEqual(trial.run(args, report), "passed")
                self.assertEqual(report["vertices"], 123)
                self.assertEqual(report["ply_sha256"], trial.digest(job.output_path))
                self.assertEqual(report["generation"], "passed")

    def test_ply(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "trial.ply"
            header = ("ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\n"
                      "property float y\nproperty float z\nproperty float opacity\nend_header\n")
            path.write_text(header + "1 2 3 0.5\n")
            self.assertEqual(trial.inspect_ply(path), 1)
            path.write_text(header + "1 2 3 nan\n")
            with self.assertRaises(ValueError):
                trial.inspect_ply(path)


if __name__ == "__main__":
    unittest.main()
