"""Shared by the API, sampler and mesh subprocesses."""
import os
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
CUSTOM = os.environ.get("BUDGET3D_DATA_DIR")
DATA = Path(CUSTOM).expanduser().resolve() if CUSTOM else RUNTIME


def storage_path(relative, legacy):
    return DATA / relative if CUSTOM else legacy


def mesh_models(root):
    return storage_path("models/mesh", root / "third_party/ComfyUI/models")


IDOL = storage_path("models/budget3d", RUNTIME / "third_party/Budget3D/weights")
OUTPUTS = DATA / "outputs"
UPLOADS = DATA / "uploads"
