import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from review_gpu_trials import classify, main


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
