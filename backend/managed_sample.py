"""Run the upstream sampler using Model Management paths, without a hub cache."""
import os
from pathlib import Path

import storage_paths as storage
import runpy
import sys

if __name__ == "__main__":
    root = Path.cwd()
    sys.path.insert(0, str(root))
    weights = storage.IDOL
    os.environ["BUDGET3D_FLUX2_VAE"] = str(weights / "flux")
    os.environ["BUDGET3D_DINOV3"] = str(weights / "dinov3/vith16plus_lvd1689m")
    from budget3d.models import load
    load.idol_weights_dir = lambda: str(weights / "idol")
    runpy.run_path(str(root / "scripts/sample.py"), run_name="__main__")
