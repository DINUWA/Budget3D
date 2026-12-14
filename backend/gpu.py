"""GPU detection and quality presets for Budget3D Studio.

Presets map the user-facing Low / Medium / High settings to the actual
model behaviour:
  Low    -> Budget3D-Idol-Turbo (5 steps), 40% token budget
  Medium -> Budget3D-Idol (50 steps),  50% token budget
  High   -> Budget3D-Idol (50 steps), 100% token budget
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Lock
import sys
import os
import amd_setup
import subprocess
from runtime_policy import CUDA_LOW_MIN_GIB, engine_plans, select_runtime
import json

PRESETS = {
    "low": {
        "label": "Low",
        "model": "turbo",
        "steps": 5,
        "budget": 0.40,
        "min_vram_gb": CUDA_LOW_MIN_GIB,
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


@lru_cache(maxsize=1)
def triton_available() -> bool:
    """torch.compile (--fast) needs Triton, which is not installable on Windows by default."""
    try:
        import triton  # type: ignore  # noqa: F401
        return True
    except Exception:
        return False


def vendor(name):
    label = name.upper()
    if "NVIDIA" in label or "GEFORCE" in label:
        return "NVIDIA"
    if "AMD" in label or "RADEON" in label:
        return "AMD"
    if "INTEL" in label:
        return "Intel"
    return "Other"


@lru_cache(maxsize=1)
def adapters():
    '''Inventory once per launch. Win32_VideoController.AdapterRAM can overflow.'''
    rows = []
    if sys.platform == "win32":
        try:
            result = subprocess.run([
                "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | ConvertTo-Json -Compress"
            ], capture_output=True, timeout=5, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            devices = json.loads(result.stdout.decode("utf-8-sig"))
            for entry in devices if isinstance(devices, list) else [devices]:
                name = entry["Name"]
                rows.append(dict(name=name, vendor=vendor(name), driver=entry.get("DriverVersion")))
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            pass
    return rows


def runtime_probe():
    return select_runtime()[0]


_detection_lock = Lock()


def _probe_safely():
    try:
        return runtime_probe()
    except Exception:
        return None


def _detect():
    # Health and GPU requests may arrive together on first launch. Serialize
    # cache misses, but overlap Windows inventory with the PyTorch probe.
    with _detection_lock:
        if sys.platform == "win32" and not adapters.cache_info().currsize:
            with ThreadPoolExecutor(max_workers=1) as pool:
                inventory = pool.submit(adapters)
                active = _probe_safely()
                return inventory.result(), active
        return adapters(), _probe_safely()


def gpu_info() -> dict:
    inventory, active = _detect()
    devices = [dict(row) for row in inventory]
    info = dict(available=False, name=None, vram_gb=None, recommended_preset=None,
                presets=PRESETS, order=PRESET_ORDER, triton=False, adapters=devices,
                runtime=None, native_bf16=None, capability=None, cuda_version=None)
    if active:
        info.update(active)
        info.update(available=True, runtime=active.get("runtime", "CUDA"),
                    triton=bool(active["native_bf16"] and not active.get("external")
                                and active["vram_gb"] >= 8.5 and triton_available()))
        if active["native_bf16"]:
            info["recommended_preset"] = recommend_preset(active["vram_gb"])
        if not any(d["name"] == active["name"] for d in devices):
            devices.append(dict(name=active["name"], vendor=vendor(active["name"]), driver=None))
    else:
        info["name"] = devices[0]["name"] if devices else None
    info["amd"] = {
        "eligible": any(amd_setup.supported(d["name"]) for d in devices),
        "configured": bool(amd_setup.managed_python() or os.environ.get("BUDGET3D_ROCM_PYTHON")),
        "preferred": os.environ.get("BUDGET3D_PREFER_ROCM") == "1",
    }
    info["engines"] = engine_plans(info)
    if info["engines"]["budget3d"]["experimental"] and info["engines"]["budget3d"]["enabled"]:
        info["recommended_preset"] = "low"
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
