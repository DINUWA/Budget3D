"""GPU detection and quality presets for Budget3D Studio.

Presets map the user-facing Low / Medium / High settings to the actual
model behaviour:
  Low    -> Budget3D-Idol-Turbo (5 steps), 40% token budget
  Medium -> Budget3D-Idol (50 steps),  50% token budget
  High   -> Budget3D-Idol (50 steps), 100% token budget
"""

from __future__ import annotations

import shutil
import subprocess
import json

PRESETS = {
    "low": {
        "label": "Low",
        "model": "turbo",
        "steps": 5,
        "budget": 0.40,
        "min_vram_gb": 6.5,
        "description": "Budget3D-Idol-Turbo (5 steps) @ 40% tokens - fastest",
    },
    "medium": {
        "label": "Medium",
        "model": "idol",
        "steps": 50,
        "budget": 0.50,
        "min_vram_gb": 8.5,
        "description": "Budget3D-Idol (50 steps) @ 50% tokens - balanced",
    },
    "high": {
        "label": "High",
        "model": "idol",
        "steps": 50,
        "budget": 1.00,
        "min_vram_gb": 10.5,
        "description": "Budget3D-Idol (50 steps) @ 100% tokens - best quality",
    },
}

PRESET_ORDER = ["low", "medium", "high"]


def triton_available() -> bool:
    """torch.compile (--fast) needs Triton, which is not installable on Windows by default."""
    try:
        import triton  # type: ignore  # noqa: F401
        return True
    except Exception:
        return False


def gpu_info() -> dict:
    """Detect NVIDIA GPU and VRAM. Never raises; returns disabled state on failure."""
    info = {"available": False, "name": None, "vram_gb": None,
            "recommended_preset": None, "presets": PRESETS, "order": PRESET_ORDER,
            "triton": triton_available()}

    torch = None
    try:
        import torch  # type: ignore
        torch = torch
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            info["available"] = True
            info["name"] = props.name
            info["vram_gb"] = round(props.total_memory / 1024 ** 3, 1)
    except Exception:
        pass

    if not info["available"]:
        # Fall back to nvidia-smi so we can still advise before torch is installed.
        smi = shutil.which("nvidia-smi")
        if smi:
            try:
                out = subprocess.run(
                    [smi, "--query-gpu=name,memory.total",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=10)
                name, mem = out.stdout.strip().splitlines()[0].split(", ")
                info["available"] = True
                info["name"] = name
                info["vram_gb"] = round(int(mem) / 1024, 1)
            except Exception:
                pass

    if info["available"] and info["vram_gb"] is not None:
        info["recommended_preset"] = recommend_preset(info["vram_gb"])
    return info


def recommend_preset(vram_gb: float) -> str | None:
    """Highest preset whose VRAM requirement fits."""
    for preset in reversed(PRESET_ORDER):  # high -> low
        if vram_gb >= PRESETS[preset]["min_vram_gb"]:
            return preset
    return None


def can_run(vram_gb: float, preset: str) -> bool:
    spec = PRESETS.get(preset)
    return spec is not None and vram_gb >= spec["min_vram_gb"]


if __name__ == "__main__":
    print(json.dumps(gpu_info(), indent=2))
