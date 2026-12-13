"""Install the optional AMD Windows stack without changing the CUDA interpreters."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "third_party/ComfyUI-Direct3D-V3/.runtime"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Budget3D Studio/runtimes"
ACTIVE = HOME / "rocm-7.2.1.txt"
REPO = "https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/"
SDK = [REPO + f"rocm_sdk_{name}-7.2.1-py3-none-win_amd64.whl"
       for name in ("core", "devel", "libraries_custom")] + [REPO + "rocm-7.2.1.tar.gz"]
TORCH = [REPO + name + "%2Brocm7.2.1-cp312-cp312-win_amd64.whl"
         for name in ("torch-2.9.1", "torchvision-0.24.1")]
PACKAGES = ["transformers==4.57.6", "diffusers==0.36.0", "huggingface_hub==0.35.3",
            "safetensors==0.8.0", "tensordict==0.10.0", "accelerate==1.14.0",
            "numpy==2.2.6", "scipy==1.17.0", "pillow==12.1.1", "einops==0.8.2",
            "opencv-python-headless==4.13.0.92", "plyfile>=1.1", "tqdm", "pyyaml"]


def supported(name):
    # Discrete Radeon entries from AMD's Windows 7.2.1 compatibility table.
    return bool(re.fullmatch(r"(?:AMD )?RADEON (?:RX (?:9070(?: XT)?|9060 XT|7900 XTX|7700)"
                             r"|AI PRO R9700|PRO W7900(?: DUAL SLOT)?)", " ".join(name.upper().split())))


def managed_python():
    try:
        version = ACTIVE.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"amd-[a-zA-Z0-9_-]+", version):
            exe = HOME / version / "python.exe"
            if exe.is_file():
                return str(exe)
    except (OSError, UnicodeError):
        pass
    return None


def prepare(base, folder):
    # The bundled Python lacks Windows venv launchers. Copy only its stdlib and DLLs.
    shutil.copytree(base, folder, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
        "site-packages", "__pycache__", "Scripts", "include", "libs", "tcl"))
    exe = str(folder / "python.exe")
    subprocess.run([exe, "-I", "-m", "ensurepip"], check=True)
    return exe


def eligible():
    from gpu import adapters
    return (sys.platform == "win32" and sys.getwindowsversion().build >= 22000
            and any(supported(row["name"]) for row in adapters()))


def verify(exe):
    probe = subprocess.run([exe, "-I", "-B", str(ROOT / "backend/runtime_policy.py")],
                           capture_output=True, timeout=180, check=True)
    result = json.loads(probe.stdout)
    if not result or result["runtime"] != "ROCm" or result["vram_gb"] < 7.5:
        raise RuntimeError("ROCm failed the GPU or memory check.")
    return result["name"]


def install():
    if not eligible():
        raise RuntimeError("No supported discrete AMD GPU found for ROCm 7.2.1.")
    existing = managed_python()
    if existing:
        try:
            print("Reusing Radeon runtime for", verify(existing))
            return
        except (RuntimeError, ValueError, KeyError, OSError, subprocess.SubprocessError):
            print("Radeon check failed. Preparing a separate replacement.")
    HOME.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="amd-", dir=HOME))
    try:
        exe = prepare(BASE, folder)
        pip = [exe, "-I", "-m", "pip", "--isolated", "install", "--no-cache-dir",
               "--disable-pip-version-check", "--no-input", "--progress-bar", "off", "--timeout", "90"]
        subprocess.run(pip + SDK, check=True)
        subprocess.run(pip + TORCH + PACKAGES, check=True)
        name = verify(exe)
        marker = HOME / (folder.name + ".txt")
        marker.write_text(folder.name, encoding="utf-8")
        marker.replace(ACTIVE)
        print("AMD runtime ready:", name)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


if __name__ == "__main__":
    if "--detect" in sys.argv:
        sys.exit(0 if eligible() else 2)
    install()
