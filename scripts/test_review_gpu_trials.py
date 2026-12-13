import contextlib
import io
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from review_gpu_trials import PHASE13_BACKEND, classify, main, review
from gpu_trial import digest


def trial(target):
    amd = target == "radeon"
    return dict(target=target, status="passed", generation="passed", seconds=120.5,
                vertices=262144, engines={"budget3d": True}, fallback=False,
                amd_preferred=amd, image="private.png",
                gpu=dict(available=True, runtime="ROCm" if amd else "CUDA",
                         name="AMD Radeon RX 9070" if amd else "NVIDIA GeForce GTX 1080"))


class TestReview(unittest.TestCase):
    def test_strict_targets(self):
        data = trial("gtx")
        self.assertEqual(classify(data, "radeon"), "wrong_target")
        data["gpu"]["name"] = "NVIDIA GeForce RTX 5070"
        self.assertEqual(classify(data, "gtx"), "expected_gtx")
        data = trial("radeon")
        data["gpu"]["runtime"] = "CUDA"
        self.assertEqual(classify(data, "radeon"), "expected_radeon_rocm")

    def test_probe_is_incomplete(self):
        data = dict(trial("gtx"), status="ready", generation="not_run")
        self.assertEqual(classify(data, "gtx"), "probe_only")

    def test_inconsistent_reports(self):
        for fields in (dict(fallback=True), dict(amd_preferred=False), dict(vertices=True),
                       dict(vertices=0), dict(seconds=float("nan")), dict(seconds=None),
                       dict(generation="failed"), dict(status="invalid_ply"),
                       dict(engines={"budget3d": "true"}), dict(gpu=[])):
            with self.subTest(fields=fields):
                self.assertNotEqual(classify(dict(trial("radeon"), **fields), "radeon"), "passed")

    def test_summary_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            root = Path(folder)
            args = []
            for key in ("gtx", "radeon"):
                path = root / key
                path.write_text(json.dumps(trial(key)), encoding="utf-8-sig")
                args.extend(["--" + key, str(path)])
            out = root / "summary.json"
            args.extend(["--output", str(out)])
            self.assertEqual(main(args), 0)
            original = out.read_text()
            self.assertTrue(json.loads(original)["both_reports_passed"])
            self.assertNotIn("private", original)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(args)
            self.assertEqual(out.read_text(), original)

    def test_strict_output_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "gpu.json"
            ply = root / "outputs" / "trial.ply"
            ply.parent.mkdir()
            data = dict(trial("gtx"), vertices=1)

            def result():
                path.write_text(json.dumps(data))
                return review(path, "gtx", verify=True)["result"]

            self.assertEqual(result(), "unexpected_backend")
            data["backend_sha256"] = dict(PHASE13_BACKEND, **{
                "pipeline.py": "22e7938bca795eab1bcefce05a0755cc03bdb9ac28c754f7bdee91f0c510b094"
            })
            self.assertEqual(result(), "unexpected_backend")
            data["backend_sha256"] = PHASE13_BACKEND
            self.assertEqual(result(), "missing_ply")
            header = ("ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\n"
                      "property float y\nproperty float z\nend_header\n")
            ply.write_text(header + "1 2 3\n")
            data["ply_sha256"] = digest(ply)
            self.assertEqual(result(), "passed")
            data["vertices"] = 2
            self.assertEqual(result(), "vertex_mismatch")
            ply.write_text(header + "1 2 nan\n")
            self.assertEqual(result(), "ply_mismatch")
            data["ply_sha256"] = digest(ply)
            self.assertEqual(result(), "invalid_ply")

    def test_isolated_kit_pair(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cmd = [sys.executable, "-I", "-B", str(Path(__file__).with_name("review_gpu_trials.py")),
                   "--verify-outputs"]
            for target in ("gtx", "radeon"):
                ply = root / target / "outputs" / "trial.ply"
                ply.parent.mkdir(parents=True)
                ply.write_text("ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\n"
                               "property float y\nproperty float z\nend_header\n1 2 3\n")
                data = dict(trial(target), vertices=1, backend_sha256=PHASE13_BACKEND,
                            ply_sha256=digest(ply))
                path = root / target / "gpu.json"
                path.write_text(json.dumps(data))
                cmd.extend(["--" + target, str(path)])
            result = subprocess.run(cmd, capture_output=True, check=True)
            self.assertTrue(json.loads(result.stdout)["both_reports_passed"])
            ply.write_text("changed")
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["radeon"]["result"], "ply_mismatch")

    def test_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as buf:
            path = Path(folder) / "gpu.json"
            path.write_text("{")
            self.assertEqual(main(["--gtx", str(path)]), 1)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["gtx"]["result"], "unreadable")
            self.assertEqual(data["radeon"]["result"], "missing")


if __name__ == "__main__":
    unittest.main()
