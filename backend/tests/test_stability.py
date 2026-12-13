import io
from collections import deque
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import lru_cache
from unittest.mock import Mock, patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import gpu
import pipeline
import ply_transform
import runtime_policy
import sequential_sample
import trellis


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.job = pipeline.Job("test", dict(model="turbo", image_path="fixture.png", budget=0.4))
        for ctx in (patch.object(pipeline.storage, "OUTPUTS", self.root),
                    patch.dict(pipeline.CKPT, turbo=Path(__file__))):
            ctx.start()
            self.addCleanup(ctx.stop)

    def tearDown(self):
        self.assertFalse(pipeline.GPU_LOCK.locked())
        self.assertIsNone(self.job._proc)

    def write_sample(self, job, cmd, *, staged):
        path = Path(cmd[cmd.index("--out") + 1])
        path.write_text("ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\n"
                        "property float y\nproperty float z\nend_header\n1 2 3\n")
        path.with_name("test_input.png").write_bytes(b"sample")
        self.assertFalse(list(self.root.glob("*.ply")))

    def test_success_and_late_cancel(self):
        with patch.object(pipeline, "run_with_recovery", self.write_sample):
            pipeline._run(self.job)
        self.assertEqual(self.job.status, "done", self.job.error)
        self.assertEqual(self.job.output_path, self.root / "test.ply")
        self.assertEqual({p.name for p in self.root.iterdir()},
                         {"test.ply", "test_input.png", "test.json"})
        pipeline.cancel_job(self.job)
        self.assertFalse(self.job._cancel.is_set())

    def test_cancel_during_orientation(self):
        with patch.object(pipeline, "run_with_recovery", self.write_sample), \
                patch.object(ply_transform, "make_y_up", side_effect=lambda _: pipeline.cancel_job(self.job)):
            pipeline._run(self.job)
        self.assertEqual(self.job.error, "cancelled")
        self.assertFalse(list(self.root.iterdir()))

    def test_failed_attempt_cannot_be_restored_or_reused(self):
        old = self.root / "test.ply"
        old.write_bytes(b"existing")

        def attempt(job, cmd):
            path = Path(cmd[cmd.index("--out") + 1])
            if not job.params.get("memory_retry"):
                path.write_bytes(b"partial")
                path.with_name("test_input.png").touch()
                return 1, True
            self.assertFalse(list(path.parent.iterdir()))
            return 0, False

        with patch.object(pipeline, "_attempt", attempt):
            pipeline._run(self.job)
        self.assertEqual(self.job.status, "error")
        self.assertEqual(list(self.root.iterdir()), [old])
        self.assertEqual(old.read_bytes(), b"existing")

    def test_cancel_while_queued(self):
        with pipeline.GPU_LOCK, patch.object(pipeline, "start_worker") as start:
            pipeline.cancel_job(self.job)
            pipeline._run(self.job)
            start.assert_not_called()
            self.assertTrue(pipeline.GPU_LOCK.locked())
        self.assertEqual(self.job.error, "cancelled")

    def test_cancel_during_worker_launch(self):
        proc = Mock(stdout=io.StringIO())
        proc.poll.return_value = None

        def launch(*args, **kwargs):
            pipeline.cancel_job(self.job)
            return proc

        with patch.object(pipeline, "start_worker", launch):
            pipeline._run(self.job)
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()
        self.assertTrue(proc.stdout.closed)
        self.assertEqual(self.job.error, "cancelled")

    def test_silent_real_worker_cancel(self):
        started = threading.Event()
        child = []

        def observe(job, cmd, lines):
            child.append(job._proc)
            started.set()
            return read(job, cmd, lines)

        read = pipeline._read_progress
        errors = []

        def run():
            try:
                pipeline.run_with_recovery(self.job, [sys.executable, "-c", "import time; time.sleep(15)"])
            except RuntimeError as exc:
                errors.append(str(exc))

        with patch.object(pipeline, "_read_progress", observe), patch.object(pipeline, "REPO_DIR", self.root):
            thread = threading.Thread(target=run)
            thread.start()
            self.assertTrue(started.wait(5))
            pipeline.cancel_job(self.job)
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, ["Cancelled"])
        self.assertIsNotNone(child[0].poll())
        self.assertTrue(child[0].stdout.closed)

    def test_stage_peaks_are_independent(self):
        lines = ["DINOv3: peak 9.1 MiB allocated, 22.0 MiB reserved",
                 "Sampling: peak 1994.1 MiB allocated, 2338.0 MiB reserved",
                 "Decoding: peak 787.1 MiB allocated, 2464.0 MiB reserved"]
        pipeline._read_progress(self.job, [], lines)
        self.assertEqual(self.job.params["peak_allocated_mib"], 1994.1)
        self.assertEqual(self.job.params["peak_reserved_mib"], 2464.0)

    def test_helper_launch_cancel(self):
        import direct3d
        proc = Mock(stdout=io.StringIO())
        proc.poll.return_value = None

        def launch(*args, **kwargs):
            pipeline.cancel_job(self.job)
            return proc

        with patch.object(direct3d, "start_worker", launch), self.assertRaisesRegex(RuntimeError, "cancelled"):
            direct3d._run_helper(self.job, [], io.StringIO(), deque())
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()
        self.assertTrue(proc.stdout.closed)

    def test_invalid_result_is_not_published(self):
        def corrupt(job, cmd, *, staged):
            staged.write_bytes(b"partial output")

        with patch.object(pipeline, "run_with_recovery", corrupt):
            pipeline._run(self.job)
        self.assertEqual(self.job.status, "error")
        self.assertFalse(list(self.root.iterdir()))

    def test_trellis_launch_cancel(self):
        self.job.params.update(resolution=512, texture_size=1024, seed=42, steps=1,
                               target_faces=1000, offload=True, _output_dir=str(self.root))
        proc = Mock(stdout=io.StringIO())
        proc.poll.return_value = None

        def launch(*args, **kwargs):
            (self.root / "test.glb.partial").touch()
            pipeline.cancel_job(self.job)
            return proc

        with patch.object(trellis, "start_worker", launch):
            trellis.run(self.job)
        self.assertEqual(self.job.error, "cancelled")
        self.assertFalse((self.root / "test.glb.partial").exists())
        self.assertTrue(proc.stdout.closed)
        proc.kill.assert_called_once()

    @unittest.skipUnless(os.name == "nt", "Windows job objects")
    def test_backend_crash_reaps_worker(self):
        # The worker inherits the stdout pipe. EOF must follow the abrupt parent exit.
        code = """
import os, sys
from worker_process import start_worker
child = start_worker([sys.executable, "-c", "import time; time.sleep(12)"], stdout=sys.stdout)
print("started", flush=True)
os._exit(0)
"""
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=BACKEND,
                                capture_output=True, timeout=7, check=True, text=True)
        self.assertEqual(result.stdout.strip(), "started")


class DeviceTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows probe isolation")
    def test_isolated_builtin_probe(self):
        with patch.object(runtime_policy.subprocess, "run", return_value=Mock(stdout=b"null")) as run:
            self.assertIsNone(runtime_policy.probe())
        self.assertIn("-I", run.call_args.args[0])
        self.assertEqual(run.call_args.args[0][-1], "--builtin")

    def test_readiness_does_not_initialize_gpu(self):
        import app
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, BUDGET3D_INSTANCE="test-launch"), patch.object(gpu, "gpu_info") as detect:
            result = TestClient(app.app).get("/api/ready")
            self.assertEqual(result.status_code, 204)
            self.assertEqual(result.headers["x-budget3d-instance"], "test-launch")
            detect.assert_not_called()

    def test_parallel_first_probe(self):
        inventory_started = threading.Event()
        runtime_started = threading.Event()

        @lru_cache(maxsize=1)
        def inventory():
            inventory_started.set()
            self.assertTrue(runtime_started.wait(3))
            return []

        def runtime():
            runtime_started.set()
            return "ready" if inventory_started.wait(3) else None

        with patch.object(gpu.sys, "platform", "win32"), patch.object(gpu, "adapters", inventory), \
                patch.object(gpu, "runtime_probe", runtime):
            self.assertEqual(gpu._detect(), ([], "ready"))
            self.assertEqual(gpu._detect(), ([], "ready"))
        self.assertEqual(inventory.cache_info().misses, 1)

    def test_allocator_headroom_and_hybrid_hip(self):
        torch = Mock()
        torch.cuda.mem_get_info.return_value = (10 * 2**30, 12 * 2**30)
        self.assertTrue(sequential_sample.low_encoder_memory(torch, False, 3072))
        self.assertFalse(sequential_sample.low_encoder_memory(torch, False, 5120))
        torch.cuda.current_device.return_value = 1
        torch.cuda.get_device_properties.return_value.total_memory = 8 * 2**30
        with patch.dict(os.environ):
            sequential_sample.configure_device(torch, 1, 4096)
        torch.cuda.set_device.assert_called_once_with(1)
        torch.cuda.get_device_properties.assert_called_once_with(1)
        torch.cuda.set_per_process_memory_fraction.assert_called_once_with(0.5, 1)

    def test_discrete_radeon_before_larger_shared_adapter(self):
        torch = Mock()
        torch.cuda.device_count.return_value = 2
        rows = [dict(name="AMD Radeon 740M Graphics", vram_gb=16, device_index=0),
                dict(name="AMD Radeon RX 9060 XT", vram_gb=8, device_index=1)]
        with patch.dict(sys.modules, torch=torch), patch.object(runtime_policy, "probe_device", side_effect=rows):
            self.assertEqual(runtime_policy.probe_devices(), rows[1])
