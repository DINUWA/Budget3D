"""Run from the staged studio directory using python.exe -I -B."""
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "backend"))
import app
import torch

assert Path(torch.__file__).resolve().is_relative_to(root)
assert (root / "third_party/Budget3D/scripts/sample.py").is_file()
assert (root / "standalone.flag").is_file()
health = app.health()
assert health["ok"] and health["repo_ok"]
assert set(health["weights_present"].values()) == {"False"}
print("Backend", app.app.version, "Torch", torch.__version__, health["weights_present"])
