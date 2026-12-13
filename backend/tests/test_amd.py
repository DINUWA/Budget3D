import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import amd_setup as setup
import runtime_policy as policy


class RadeonTests(unittest.TestCase):
    def test_adapter_names(self):
        for name in ("AMD Radeon RX 7900 XTX", "Radeon RX 9070 XT", "AMD Radeon PRO W7900 Dual Slot"):
            self.assertTrue(setup.supported(name))
        for name in ("AMD Radeon 740M Graphics", "Radeon RX 7900 XT", "Radeon RX 7700 XT", "NVIDIA"):
            self.assertFalse(setup.supported(name))

    def test_skip_before_network(self):
        with patch.object(setup, "eligible", return_value=False), patch.object(setup, "prepare") as prepare:
            with self.assertRaises(RuntimeError):
                setup.install()
            prepare.assert_not_called()

    def test_hybrid_selection(self):
        torch = Mock()
        torch.cuda.device_count.return_value = 4
        results = [RuntimeError(), dict(vram_gb=6), dict(vram_gb=8), dict(vram_gb=16, device_index=3)]
        with patch.dict(sys.modules, torch=torch), patch.object(policy, "probe_device", side_effect=results):
            self.assertEqual(policy.probe_devices()["device_index"], 3)

    def test_preference_fallback(self):
        self.addCleanup(policy.select_runtime.cache_clear)
        env = dict(BUDGET3D_PREFER_ROCM="1", BUDGET3D_ROCM_PYTHON=sys.executable)
        with patch.dict(os.environ, env), patch.object(policy, "probe", return_value=dict(runtime="CUDA")), \
                patch.object(policy.subprocess, "run") as run:
            for output, expected in [("null", "CUDA"), ("bad", "CUDA"),
                                     ("[]", "CUDA"), ('{"runtime":"ROCm"}', "CUDA"),
                                     (json.dumps(dict(runtime="ROCm", device_index=1, name="Radeon RX 9070",
                                                      vram_gb=16, native_bf16=False)), "ROCm")]:
                policy.select_runtime.cache_clear()
                run.return_value.stdout = output
                self.assertEqual(policy.select_runtime()[0]["runtime"], expected)

    def test_amd_engines(self):
        plans = policy.engine_plans(dict(available=True, runtime="ROCm", external=True,
                                         native_bf16=False, vram_gb=12))
        idol = plans.pop("budget3d")
        self.assertTrue(all(idol[k] for k in ("enabled", "sequential", "cpu_encoder", "experimental")))
        self.assertEqual(idol["precision"], "fp32")
        self.assertFalse(any(row["enabled"] for row in plans.values()))

    def test_transaction_and_reuse(self):
        def prepare(base, folder):
            exe = folder / "python.exe"
            exe.touch()
            return str(exe)

        with tempfile.TemporaryDirectory() as tmp, patch.object(setup, "HOME", Path(tmp)), \
                patch.object(setup, "ACTIVE", Path(tmp, "active.txt")), patch.object(setup, "eligible", return_value=True), \
                patch.object(setup, "prepare", side_effect=prepare), patch.object(setup.subprocess, "run") as run:
            setup.ACTIVE.write_text("../escape")
            self.assertIsNone(setup.managed_python())
            run.return_value.stdout = json.dumps(dict(runtime="ROCm", vram_gb=8, name="Test"))
            setup.install()
            previous = setup.managed_python()
            self.assertTrue(Path(previous).is_file())
            run.reset_mock()
            setup.install()
            self.assertEqual(run.call_count, 1)
            run.return_value.stdout = "null"
            with self.assertRaises(RuntimeError):
                setup.install()
            self.assertEqual(setup.managed_python(), previous)
            self.assertEqual(len(list(Path(tmp).glob("amd-*"))), 1)

    def test_selected_index_reaches_sampler(self):
        import pipeline
        job = pipeline.Job("amd-test", dict(model="idol", image_path="input.png", sequential=True,
                                            precision="fp32", cpu_encoder=True, fast=False))
        with tempfile.TemporaryDirectory() as tmp, patch.object(pipeline.storage, "OUTPUTS", Path(tmp)), \
                patch.dict(pipeline.CKPT, idol=Path(__file__)), patch.object(pipeline, "run_with_recovery") as run, \
                patch.object(policy, "select_runtime", return_value=(dict(runtime="ROCm", device_index=2), "amd.exe")):
            pipeline._run(job)
            args = run.call_args.args[1]
            self.assertEqual(args[0], "amd.exe")
            self.assertEqual(args[args.index("--hip-index") + 1], "2")
            self.assertIn("--cpu-encoder", args)
            self.assertNotIn("--fast", args)
