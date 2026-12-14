import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pipeline


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.job = pipeline.Job("test", {"budget": 0.4, "precision": "bf16"})
        self.cmd = ["python", "-X", "utf8", "sample.py", "--budget", "0.4", "--fast"]

    def test_oom_restarts_once(self):
        first = Mock(stdout=["torch.OutOfMemoryError: CUDA out of memory"])
        first.wait.return_value = 1
        second = Mock(stdout=[])
        second.wait.return_value = 0
        with patch.object(pipeline.subprocess, "Popen", side_effect=[first, second]) as launch:
            pipeline.run_with_recovery(self.job, self.cmd)
        args = launch.call_args.args[0]
        self.assertEqual(launch.call_count, 2)
        self.assertIn("--cpu-encoder", args)
        self.assertNotIn("--fast", args)
        self.assertIn("bf16", args)
        self.assertEqual(self.job.params["budget"], 0.4)

    def test_cpu_retry_reduces_budget_once(self):
        with patch.object(pipeline, "_attempt", return_value=(1, True)) as run:
            with self.assertRaisesRegex(RuntimeError, "after retry"):
                pipeline.run_with_recovery(self.job, self.cmd + ["--cpu-encoder"])
        self.assertEqual(run.call_count, 2)
        self.assertEqual(self.job.params["requested_budget"], 0.4)
        self.assertEqual(self.job.params["budget"], 0.2)

    def test_no_retry_for_unrelated_error_or_cancel(self):
        with patch.object(pipeline, "_attempt", return_value=(1, False)) as run:
            with self.assertRaisesRegex(RuntimeError, "exited"):
                pipeline.run_with_recovery(self.job, self.cmd)
            self.job._cancel.set()
            with self.assertRaisesRegex(RuntimeError, "Cancelled"):
                pipeline.run_with_recovery(self.job, self.cmd)
        run.assert_called_once()
