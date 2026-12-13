import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import pipeline
import sequential_sample


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app)
        self.url = "/api/gpu/check"

    def test_isolated_probe(self):
        result = dict(target="radeon", gpu={"runtime": "CUDA"}, fallback=True, status="expected_rocm")
        with patch.object(app.subprocess, "run", return_value=Mock(stdout=json.dumps(result))) as run:
            response = self.client.post(self.url, params={"target": "radeon"})
            self.assertEqual(response.json(), result)
            self.assertIn("-I", run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-3:], ["--target", "radeon", "--stdout"])
            self.assertFalse(pipeline.GPU_LOCK.locked())

    def test_busy_or_invalid(self):
        with patch.object(app.subprocess, "run") as run:
            with pipeline.GPU_LOCK:
                self.assertEqual(self.client.post(self.url).status_code, 409)
            self.assertEqual(self.client.post(self.url, params={"target": "invalid"}).status_code, 422)
            run.assert_not_called()

    def test_failures_release_lock(self):
        for failure, code in [(subprocess.TimeoutExpired("probe", 1), 504), (OSError("private"), 503)]:
            with patch.object(app.subprocess, "run", side_effect=failure):
                response = self.client.post(self.url)
                self.assertEqual(response.status_code, code)
                self.assertNotIn("private", response.text)
                self.assertFalse(pipeline.GPU_LOCK.locked())

    def test_invalid_report(self):
        with patch.object(app.subprocess, "run", return_value=Mock(stdout="{}")):
            self.assertEqual(self.client.post(self.url).status_code, 503)

    def test_free_memory(self):
        torch = Mock()
        torch.cuda.mem_get_info.return_value = (3072 * 1024**2, 8 * 1024**3)
        self.assertTrue(sequential_sample.low_encoder_memory(torch, False))
        self.assertFalse(sequential_sample.low_encoder_memory(torch, True))
        torch.cuda.mem_get_info.side_effect = RuntimeError()
        self.assertFalse(sequential_sample.low_encoder_memory(torch, False))

    def test_adaptive_cpu_retry(self):
        job = pipeline.Job("trial", {"budget": 0.4, "precision": "fp32"})
        cmd = ["python", "-X", "utf8", "sequential_sample.py", "--budget", "0.4"]
        first = Mock(stdout=["GPU headroom low, switching image encoders to CPU", "HIP out of memory"])
        first.wait.return_value = 1
        second = Mock(stdout=[])
        second.wait.return_value = 0
        with patch.object(pipeline.subprocess, "Popen", side_effect=[first, second]) as launch:
            pipeline.run_with_recovery(job, cmd)
            self.assertEqual(launch.call_args.args[0].count("--cpu-encoder"), 1)
            self.assertEqual(job.params["budget"], 0.2)
