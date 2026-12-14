import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class StorageTests(unittest.TestCase):
    def test_isolated_data_root(self):
        backend = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "User Data"
            subprocess.run([sys.executable, "-B", "-c", """
from pathlib import Path
import os, direct3d, trellis, pipeline, storage_paths

root = Path(os.environ["BUDGET3D_MODELS_DIR"])
assert storage_paths.OUTPUTS.parent != root
assert pipeline.WEIGHTS_DIR == root / "budget3d"
assert trellis.MODELS == root / "mesh"
assert direct3d.find_models_dir() == root / "Direct3D-V3"
"""], cwd=backend, env=dict(os.environ, BUDGET3D_MODELS_DIR=str(directory),
                           BUDGET3D_DIRECT3D_MODELS=""), check=True)
            subprocess.run([sys.executable, "-B", "-c", """
from pathlib import Path
import os
import app, direct3d, model_manager, pipeline, trellis, storage_paths

root = Path(os.environ["BUDGET3D_DATA_DIR"]).resolve()
assert app.OUTPUTS_DIR == root / "outputs"
assert app.UPLOADS_DIR == root / "uploads"
assert pipeline.CKPT["idol"].parent == root / "models/budget3d"
assert trellis.MODELS == root / "models/mesh"
assert direct3d.find_models_dir() == root / "models/Direct3D-V3"
assert not pipeline.REPO_DIR.is_relative_to(root)
assert not trellis.PYTHON.is_relative_to(root)
for spec in model_manager._model_specs():
    for item in spec["files"] + spec.get("aux_files", []):
        assert item["path"].is_relative_to(root / "models"), item["path"]
target = trellis.MODELS / trellis.BIREFNET_WEIGHT
target.parent.mkdir(parents=True)
target.write_bytes(b"fixture")
assert trellis.status()["bg_removal_ready"]
model_manager.uninstall_model("birefnet")
assert not target.exists()
"""], cwd=backend, env=dict(os.environ, BUDGET3D_DATA_DIR=str(directory), BUDGET3D_MODELS_DIR="",
                           BUDGET3D_DIRECT3D_MODELS=""), check=True)
