"""Shared by the API, sampler and mesh subprocesses."""
import os
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1]
CUSTOM = os.environ.get("BUDGET3D_DATA_DIR")
DATA = Path(CUSTOM).expanduser().resolve() if CUSTOM else RUNTIME


def storage_path(relative, legacy):
    return DATA / relative if CUSTOM else legacy


MODEL_OVERRIDE = os.environ.get("BUDGET3D_MODELS_DIR")
MODELS = Path(MODEL_OVERRIDE).expanduser().resolve() if MODEL_OVERRIDE else (DATA / "models" if CUSTOM else None)
if not MODEL_OVERRIDE and (RUNTIME / "standalone.flag").is_file() and (RUNTIME / "models").is_dir():
    MODELS = RUNTIME / "models"


def mesh_models(root):
    return MODELS / "mesh" if MODELS else root / "third_party/ComfyUI/models"


IDOL = MODELS / "budget3d" if MODELS else RUNTIME / "third_party/Budget3D/weights"
OUTPUTS = DATA / "outputs"
UPLOADS = DATA / "uploads"
PROJECTS = DATA / "projects"
