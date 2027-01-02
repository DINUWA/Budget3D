"""Locate the shared Python runtime used by the API and every engine worker."""
import os
from pathlib import Path


def worker_python(root, *legacy):
    """Return the shared interpreter, falling back to older per-engine runtimes."""
    override = os.environ.get("BUDGET3D_RUNTIME_PYTHON")
    if override:
        return Path(override)
    root = Path(root)
    candidates = [root / "python/python.exe", root / "backend/.venv-shared/Scripts/python.exe"]
    candidates += [Path(path) for path in legacy if path]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    # Report the expected location even when it is missing, so readiness checks
    # can clearly explain what has not been prepared yet.
    return candidates[0] if (root / "standalone.flag").exists() else candidates[1]
