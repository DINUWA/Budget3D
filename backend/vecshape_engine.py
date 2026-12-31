"""VecShape assets shared by the API, offline packaging and mesh process."""
import os
from pathlib import Path

import storage_paths as storage

ROOT = Path(os.environ.get("BUDGET3D_TRELLIS_ROOT", Path(__file__).resolve().parents[1]))
MODEL_DIR = (storage.MODELS or ROOT / "models") / "VecShape"
DEPS = ROOT / ".runtime-cache/vecshape-deps"
DINO = "dinov2-large.safetensors"
WEIGHTS = {
    "model.safetensors": ("dit/model.safetensors", 15055389024),
    "model_vae_decoder.safetensors": ("vae_decoder/model.safetensors", 2380264316),
}


def dino_path():
    # The external ComfyUI copy is read-only and never a model-manager deletion target.
    local = MODEL_DIR / DINO
    shared = storage.mesh_models(ROOT) / "clip_vision" / DINO
    if local.is_file():
        return local
    if shared.is_file() and shared.stat().st_size == 1217522888:
        return shared
    if not (ROOT / "standalone.flag").exists():
        comfy = Path(os.environ.get("BUDGET3D_ULTRATEX_COMFY",
                     "E:/ComfyUI-Easy-Install/ComfyUI-Easy-Install/ComfyUI"))
        external = comfy / "models/clip_vision" / DINO
        if external.is_file() and external.stat().st_size == 1217522888:
            return external
    return local


def status(python):
    files = {MODEL_DIR / name: size for name, (_, size) in WEIGHTS.items()}
    files[dino_path()] = 1217522888
    missing = [p.name for p, size in files.items() if not p.is_file() or p.stat().st_size != size]
    runtime = python.is_file() and all(path.is_file() for path in (
        DEPS / "skimage/measure/__init__.py", DEPS / "lazy_loader/__init__.py",
        ROOT / "backend/vecshape_worker.py", ROOT / "backend/vecshape_core/dit.json",
        ROOT / "backend/vecshape_core/vae.json", ROOT / "backend/vecshape_core/dino.json",
    ))
    return dict(ready=runtime and not missing, runtime_ready=runtime, missing_weights=missing,
                bg_removal_ready=(storage.mesh_models(ROOT) / "background_removal/birefnet.safetensors").is_file(),
                local_weights=str(MODEL_DIR), precision="fp16")
