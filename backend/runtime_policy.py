"""Engine selection for the bundled CUDA builds and optional Idol runtimes."""
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import subprocess
import sys


CUDA_LOW_MIN_GIB = 3.5


def probe():
    """Do not keep a CUDA context and PyTorch resident in the API process."""
    if sys.platform != "win32" or getattr(sys, "frozen", False):
        return probe_devices()
    proc = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--builtin"],
        capture_output=True, timeout=180, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(proc.stdout)


def probe_devices():
    import torch

    if not torch.cuda.is_available():
        return None
    if not torch.version.hip:
        return probe_device(torch, 0)
    # A hybrid AMD system may enumerate the integrated GPU first.
    candidates = []
    for index in range(torch.cuda.device_count()):
        try:
            result = probe_device(torch, index)
            if result and result["vram_gb"] >= 7.5:
                candidates.append(result)
        except Exception:
            continue
    # A shared-memory iGPU may report more memory than the discrete card.
    def rank(row):
        name = row.get("name", "").lower()
        discrete = any(tag in name for tag in ("radeon rx ", "radeon pro ", "radeon ai pro "))
        return discrete, row["vram_gb"]

    return max(candidates, key=rank, default=None)


def probe_device(torch, index):
    kind = "ROCm" if torch.version.hip else "CUDA" if torch.version.cuda else None
    if not kind or not torch.cuda.is_available():
        return None
    props = torch.cuda.get_device_properties(index)
    # Check actual matrix operations. Some older cards enumerate but lack kernels.
    x = torch.ones((16, 16), device=f"cuda:{index}")
    if (x @ x)[0, 0].item() != 16:
        return None
    if kind == "ROCm":
        # Idol uses SDPA and half-precision background removal.
        import torch.nn.functional as F
        q = x.view(1, 1, 16, 16)
        if not torch.isfinite(F.scaled_dot_product_attention(q, q, q)).all().item():
            return None
        if F.conv2d(q.half(), q.half()).item() != 256:
            return None
    bf16 = False
    if kind == "CUDA" and props.major >= 8:
        try:
            b = x.bfloat16()
            bf16 = (b @ b)[0, 0].item() == 16
        except RuntimeError:
            pass
    return dict(device_index=index, name=props.name, vram_gb=round(props.total_memory / 1024**3, 1),
                capability=f"{props.major}.{props.minor}" if kind == "CUDA" else None,
                cuda_version=torch.version.cuda, hip_version=torch.version.hip,
                runtime=kind, native_bf16=bf16)


def _valid_external(result, kind):
    if not isinstance(result, dict):
        return False
    memory = result.get("vram_gb")
    index = result.get("device_index")
    return (result.get("runtime") == ("ROCm" if kind == "ROCM" else "CUDA")
            and isinstance(result.get("name"), str) and bool(result["name"].strip())
            and type(memory) in (float, int) and 0 < memory < math.inf
            and memory >= (7.5 if kind == "ROCM" else CUDA_LOW_MIN_GIB)
            and type(index) is int and index >= 0
            and isinstance(result.get("native_bf16"), bool))


@lru_cache(maxsize=1)
def select_runtime():
    from amd_setup import managed_python
    prefer_amd = os.environ.get("BUDGET3D_PREFER_ROCM") == "1"
    order = ("ROCM", "builtin", "CUDA") if prefer_amd else ("builtin", "CUDA", "ROCM")
    for kind in order:
        if kind == "builtin":
            try:
                active = probe()
                if active:
                    return active, None
            except Exception:
                pass
            continue
        path = os.environ.get(f"BUDGET3D_{kind}_PYTHON")
        if kind == "ROCM" and not path:
            path = managed_python()
        if not path or not Path(path).is_absolute() or not Path(path).is_file():
            continue
        try:
            proc = subprocess.run([path, "-I", "-B", str(Path(__file__).resolve())],
                                  capture_output=True, timeout=180, check=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            result = json.loads(proc.stdout)
            if _valid_external(result, kind):
                return dict(result, external=True), path
        except (ValueError, KeyError, OSError, subprocess.SubprocessError):
            continue
    return None, None


def engine_plans(info):
    active = info["available"]
    native = info.get("runtime") != "ROCm" and bool(info.get("native_bf16", True))
    memory = info.get("vram_gb") or 0
    external = info.get("external", False)
    kind = info.get("runtime", "CUDA")
    low = memory < 8.5
    sequential = low or not native or external
    reason = ""
    if not active:
        amd = any(row["vendor"] == "AMD" for row in info.get("adapters", []))
        reason = ("No working CUDA or ROCm runtime. AMD needs a compatible ROCm environment."
                  if amd else "No working GPU runtime. Check the driver and PyTorch build.")
    elif kind != 'CUDA' and memory < 7.5:
        reason = "FP32 compatibility mode needs an 8 GB class GPU in this build."
    elif memory < CUDA_LOW_MIN_GIB:
        reason = "Idol Low requires a 4 GB class CUDA GPU or larger."
    idol = dict(enabled=not reason, reason=reason, sequential=sequential,
                cpu_encoder=not reason and (memory < 5.5 or kind == "ROCm"),
                precision=("bf16" if native else "fp32") if active else None,
                experimental=active and (external or not native or memory < 6.5))
    mesh_reason = ""
    if not active or external or kind != "CUDA":
        mesh_reason = "This mesh worker requires the bundled NVIDIA CUDA runtime."
    elif not native:
        mesh_reason = "The bundled mesh workers require native BF16 in this build."
    mesh = dict(enabled=not mesh_reason, reason=mesh_reason, force_offload=memory < 10.5)
    return {"budget3d": idol, "trellis2": dict(mesh), "pixal3d": dict(mesh),
            "vecshape": dict(mesh, force_offload=True),
            "pixal3d_multiview": dict(mesh), "direct3d_v3": dict(mesh, force_offload=False)}


if __name__ == "__main__":
    if sys.argv[1:] == ["--builtin"]:
        print(json.dumps(probe_devices()))
        sys.exit(0)
    # External interpreters must include the main sampler dependencies.
    import diffusers, safetensors, tensordict, transformers, torchvision, plyfile
    import torch
    if torch.version.hip:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "third_party/Budget3D"))
        from budget3d.sampling import sampler, turbo
        from budget3d.models import load
    print(json.dumps(probe_devices()))
