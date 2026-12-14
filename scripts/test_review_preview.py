import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from review_preview import BUILD, REQUIRED, lifecycle, main


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for i, (step, keys) in enumerate(REQUIRED.items()):
            count = 0 if step == "Removed" else 91677
            self.write(step, dict(
                passed=True, build=BUILD, step=step, checks=dict.fromkeys(keys, True),
                inventory=dict(managedFilesPresent=count, managedFilesExpected=count, changedOverlayFiles=0),
                utc=f"2026-01-01T10:0{i}:00.1234567Z", locationHash="A"*64, sampleHash="B"*64))

    def write(self, step, row):
        (self.root / (step + "-fixture.json")).write_text(json.dumps(row), encoding="utf-8-sig")

    def test_windows_only_cannot_pass_gpu(self):
        self.assertEqual(set(lifecycle(self.root).values()), {"passed"})
        path = self.root / "report.json"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--reports", str(self.root), "--output", str(path)]), 1)
        result = json.loads(path.read_text())
        self.assertFalse(result["trial_evidence_complete"])
        self.assertEqual(result["distribution"], "internal_only")
        self.assertNotIn("A"*64, path.read_text())

    def test_wrong_build_incomplete_and_mixed_trials(self):
        original = json.loads((self.root / "Repaired-fixture.json").read_text(encoding="utf-8-sig"))
        for field, value in (("build", "phase8-final"), ("sampleHash", "F"*64),
                             ("locationHash", None), ("passed", "true"), ("checks", {}),
                             ("utc", "2025-12-01T00:00:00Z"), ("inventory", {})):
            with self.subTest(field=field):
                self.write("Repaired", {**original, field: value})
                self.assertNotEqual(lifecycle(self.root)["Repaired"], "passed")

    def test_duplicate_missing_corrupt(self):
        (self.root / "Running-extra.json").write_text("{}")
        (self.root / "Before-fixture.json").unlink()
        (self.root / "Package-fixture.json").write_text("{")
        results = lifecycle(self.root)
        self.assertEqual(results["Package"], "unreadable")
        self.assertEqual(results["Before"], "missing")
        self.assertEqual(results["Running"], "ambiguous")
        self.assertEqual(results["Removed"], "baseline_mismatch")
