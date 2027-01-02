"""Shared runtime resolution across standalone, dev and legacy layouts."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime_env


class RuntimeEnvTests(unittest.TestCase):
    def test_standalone_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "standalone.flag").write_text("", encoding="utf-8")
            python = root / "python" / "python.exe"
            python.parent.mkdir()
            python.write_text("", encoding="utf-8")
            self.assertEqual(runtime_env.worker_python(root), python)

    def test_development_shared_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "backend" / ".venv-shared" / "Scripts" / "python.exe"
            python.parent.mkdir(parents=True)
            python.write_text("", encoding="utf-8")
            self.assertEqual(runtime_env.worker_python(root), python)

    def test_legacy_engine_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "backend" / ".venv-trellis" / "Scripts" / "python.exe"
            legacy.parent.mkdir(parents=True)
            legacy.write_text("", encoding="utf-8")
            self.assertEqual(runtime_env.worker_python(root, legacy), legacy)

    def test_override_wins_even_before_installation(self):
        target = Path(tempfile.gettempdir()) / "unprepared-python.exe"
        with patch.dict(os.environ, {"BUDGET3D_RUNTIME_PYTHON": str(target)}):
            self.assertEqual(runtime_env.worker_python(Path(tempfile.gettempdir())), target)


if __name__ == "__main__":
    unittest.main()
