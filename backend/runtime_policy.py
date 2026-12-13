"""Engine selection for the bundled CUDA builds and optional Idol runtimes."""
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
import sys


CUDA_LOW_MIN_GIB = 3.5


def probe():
    import torch

    kind = "ROCm" if torch.version.hip else "CUDA" if torch.version.cuda else None
    if not kind or not torch.cuda.is_available():
        return None
    props = torch.cuda.get_device_properties(0)
    # Check actual matrix operations. Some older cards enumerate but lack kernels.
    x = torch.ones((16, 16), device="cuda:0")
    if (x @ x)[0, 0].item() != 16:
        return None
    bf16 = False
    if kind == "CUDA" and props.major >= 8:
        try:
            b = x.bfloat16()
            bf16 = (b @ b)[0, 0].item() == 16
        except RuntimeError:
            pass
    return dict(name=props.name, vram_gb=round(props.total_memory / 1024**3, 1),
                capability=f"{props.major}.{props.minor}" if kind == "CUDA" else None,
                cuda_version=torch.version.cuda, hip_version=torch.version.hip,
                runtime=kind, native_bf16=bf16)


@lru_cache(maxsize=1)
def select_runtime():
    try:
        active = probe()
        if active:
            return active, None
    except Exception:
        pass
    for kind in ("CUDA", "ROCM"):
        path = os.environ.get(f"BUDGET3D_{kind}_PYTHON")
        if not path or not Path(path).is_absolute() or not Path(path).is_file():
            continue
        try:
            proc = subprocess.run([path, "-I", "-B", str(Path(__file__).resolve())],
                                  capture_output=True, timeout=60, check=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            result = json.loads(proc.stdout)
            if result and result["runtime"].upper() == kind:
                return dict(result, external=True), path
        except (ValueError, KeyError, OSError, subprocess.SubprocessError):
            continue
    return None, None


def engine_plans(info):
    active = info["available"]
    native = bool(info.get("native_bf16", True))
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
                cpu_encoder=not reason and memory < 5.5,
                precision=("bf16" if native else "fp32") if active else None,
                experimental=active and (external or not native or memory < 6.5))
    mesh_reason = ""
    if not active or external or kind != "CUDA":
        mesh_reason = "This mesh worker requires the bundled NVIDIA CUDA runtime."
    elif not native:
        mesh_reason = "The bundled mesh workers require native BF16 in this build."
    mesh = dict(enabled=not mesh_reason, reason=mesh_reason, force_offload=memory < 10.5)
    return {"budget3d": idol, "trellis2": dict(mesh), "pixal3d": dict(mesh),
            "pixal3d_multiview": dict(mesh), "direct3d_v3": dict(mesh, force_offload=False)}


if __name__ == "__main__":
    # External interpreters must include the main sampler dependencies.
    import diffusers, safetensors, tensordict, transformers, torchvision, plyfile
    print(json.dumps(probe()))
