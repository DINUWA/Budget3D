"""Direct3D-V3 mesh refiner runner, sharing Budget3D's GPU queue."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

import storage_paths as storage
from worker_process import start_worker

import trellis

ROOT = trellis.ROOT
HELPER_SCRIPT = Path(__file__).resolve().parent / "direct3d_helper.py"

DEFAULT_EXTERNAL_DIR = Path(
    r"E:\ComfyUI-Easy-Install\ComfyUI-Easy-Install\ComfyUI\custom_nodes\ComfyUI-Direct3D-V3"
)

GREY_CLAY_PROMPT = (
    "Render the same subject in the same view as a sharply struck high-relief graphite-gray digital master "
    "in smooth polished resin, fully isolated against pure white. Every interlocking piece has strong "
    "independent relief. A deeply recessed narrow channel with a distinctly near-black floor separates "
    "adjacent parts. Sharply defined raised lips catch a bright highlight. Retain the actual width and path "
    "of each seam. Resolve tiny real features as crisp secondary relief. Keep the base of every fine contact "
    "dark, the sloping inner wall legible and the small crest clean. Separate scales, directional facial folds, "
    "engraved motifs and part edges wherever they appear. Follow the input structure closely. Preserve "
    "interruptions, variations and smooth spaces in the original. Hard raking key, strong local cavity "
    "occlusion, a little reflected light on the shaded sidewalls, strikingly readable fine detail. Matte "
    "monochrome graphite-gray clay, all paint and printed patterns removed. Keep each valley narrow and "
    "preserve its actual interruption points and corner radii. Preserve the tiniest intentionally shaped "
    "ridges, scales and recessed joins. Flat panel interiors and all unbroken curved surfaces have perfectly "
    "clean continuous shading. Grain-free digital studio render."
)

STAGE_FILES = {
    512: "shape_transformers_512/model.safetensors",
    1024: "shape_transformers_1024/model.safetensors",
    1536: "shape_transformers_1536/model.safetensors",
}
ENCODER_FILE = "image_encoder/model.safetensors"


def find_direct3d_dir() -> Path:
    env_dir = os.environ.get("BUDGET3D_DIRECT3D_DIR")
    if env_dir:
        return Path(env_dir)
    local_dir = ROOT / "third_party/ComfyUI-Direct3D-V3"
    if (local_dir / "worker.py").is_file():
        return local_dir
    if not (ROOT / "standalone.flag").exists() and (DEFAULT_EXTERNAL_DIR / "worker.py").is_file():
        return DEFAULT_EXTERNAL_DIR
    return local_dir


def find_models_dir(d3d_dir: Path | None = None) -> Path:
    env_models = os.environ.get("BUDGET3D_DIRECT3D_MODELS")
    if env_models:
        return Path(env_models)
    if storage.MODELS:
        return storage.MODELS / "Direct3D-V3"
    local_models = ROOT / "third_party/ComfyUI/models/Direct3D-V3"
    if (local_models / "model_index.json").is_file():
        return local_models
    base = d3d_dir or find_direct3d_dir()
    return base / "models/Direct3D-V3"


def find_python(d3d_dir: Path | None = None) -> Path:
    env_py = os.environ.get("BUDGET3D_DIRECT3D_PYTHON")
    if env_py:
        return Path(env_py)
    base = d3d_dir or find_direct3d_dir()
    return base / (".runtime/python.exe" if (base / ".runtime/python.exe").exists() else ".runtime/Scripts/python.exe")


def _requested_stages(resolution: int, stage_mode: str) -> list[int]:
    if stage_mode == "cascade":
        return [r for r in (512, 1024, 1536) if r <= resolution]
    return [resolution]


def status() -> dict:
    d3d_dir = find_direct3d_dir()
    models_dir = find_models_dir(d3d_dir)
    python_exe = find_python(d3d_dir)
    worker_py = d3d_dir / "worker.py"
    runtime_ready = python_exe.is_file() and worker_py.is_file()

    missing_common = []
    if not (models_dir / "model_index.json").is_file():
        missing_common.append("model_index.json")
    if not (models_dir / ENCODER_FILE).is_file():
        missing_common.append(ENCODER_FILE)

    available_stages = [
        res
        for res, rel in STAGE_FILES.items()
        if (models_dir / rel).is_file() and (models_dir / f"shape_transformers_{res}/config.json").is_file()
    ]
    missing_stages = [rel for res, rel in STAGE_FILES.items() if res not in available_stages]
    birefnet_ready = (trellis.MODELS / trellis.BIREFNET_WEIGHT).is_file() and trellis.PYTHON.is_file()

    return {
        "ready": runtime_ready and not missing_common and len(available_stages) > 0,
        "runtime_ready": runtime_ready,
        "models_ready": not missing_common and len(available_stages) > 0,
        "available_stages": available_stages,
        "missing_weights": missing_common + missing_stages,
        "bg_removal_ready": birefnet_ready,
        "helper_ready": trellis.PYTHON.is_file(),
        "resolutions": [512, 1024, 1536],
        "direct3d_dir": str(d3d_dir),
        "models_dir": str(models_dir),
    }


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "PYTHONUTF8": "1",
            "PYTHONUNBUFFERED": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": "",
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
            "PYTORCH_CUDA_ALLOC_CONF": "backend:native",
            "PYTORCH_ALLOC_CONF": "backend:native",
        }
    )
    return env


def _run_helper(
    job,
    args: list[str],
    log_handle,
    tail: deque[str],
) -> dict:
    cmd = [
        str(trellis.PYTHON),
        "-u",
        "-X",
        "utf8",
        str(HELPER_SCRIPT),
        *args,
    ]
    result_data: dict = {}
    proc = start_worker(
        cmd,
        cwd=str(ROOT),
        env=_subprocess_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    job._proc = proc
    try:
        if job._cancel.is_set():
            raise RuntimeError("cancelled")
        for line in proc.stdout:
            log_handle.write(line)
            log_handle.flush()
            if job._cancel.is_set():
                break
            stripped = line.strip()
            if stripped.startswith("HELPER_RESULT "):
                try:
                    result_data = json.loads(stripped.removeprefix("HELPER_RESULT "))
                except ValueError:
                    pass
            elif stripped:
                tail.append(stripped)
        code = proc.wait()
        log_handle.write(f"\nHELPER_EXIT {code}\n")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout is not None:
            proc.stdout.close()
        job._proc = None

    if job._cancel.is_set():
        raise RuntimeError("cancelled")
    if code != 0:
        raise RuntimeError("Direct3D helper failed:\n" + "\n".join(tail))
    return result_data


def _inspect_image_alpha(path: Path) -> bool:
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode != "RGBA":
                return False
            extrema = im.getextrema()
            return len(extrema) >= 4 and extrema[3][0] < 255 and extrema[3][1] > 0
    except Exception:
        return False


def run(job) -> None:
    from pipeline import GPU_LOCK

    acquired = False
    tail: deque[str] = deque(maxlen=20)
    started = time.monotonic()
    p = job.params
    output = Path(p.get("_output_dir", storage.storage_path("outputs", ROOT / "outputs"))) / f"{job.job_id}.glb"
    log_path = output.with_suffix(".log")

    try:
        while not job._cancel.is_set():
            if GPU_LOCK.acquire(timeout=0.25):
                acquired = True
                break
        if job._cancel.is_set():
            return

        d3d_dir = find_direct3d_dir()
        models_dir = find_models_dir(d3d_dir)
        python_exe = find_python(d3d_dir)
        worker_py = d3d_dir / "worker.py"
        if not python_exe.is_file() or not worker_py.is_file():
            raise RuntimeError(f"Direct3D-V3 runtime not found at {d3d_dir}")

        resolution = int(p.get("resolution", 1536))
        stage_mode = str(p.get("stage_mode", "single_stage"))
        stages = _requested_stages(resolution, stage_mode)
        for st in stages:
            if not (models_dir / STAGE_FILES[st]).is_file():
                raise FileNotFoundError(f"Missing Direct3D-V3 checkpoint for stage {st}: {models_dir / STAGE_FILES[st]}")
        if not (models_dir / ENCODER_FILE).is_file():
            raise FileNotFoundError(f"Missing Direct3D-V3 DINOv3 encoder: {models_dir / ENCODER_FILE}")

        output.parent.mkdir(parents=True, exist_ok=True)
        coarse_path = Path(p["coarse_mesh_path"])
        image_path = Path(p["image_path"])
        remove_bg = bool(p.get("remove_bg", True))
        clean_coarse = bool(p.get("clean_coarse", False))
        target_faces = int(p.get("target_faces", 500000))
        smooth_normals = bool(p.get("smooth_normals", True))
        steps = int(p.get("steps", 8))

        has_alpha = _inspect_image_alpha(image_path)
        needs_bg_helper = (not has_alpha) and remove_bg
        helper_available = trellis.PYTHON.is_file()
        birefnet_available = (trellis.MODELS / trellis.BIREFNET_WEIGHT).is_file()

        if needs_bg_helper and (not helper_available or not birefnet_available):
            raise RuntimeError(
                "Reference image has no transparent background and Budget3D's BiRefNet model "
                "is not ready. Enable/install BiRefNet in Settings -> Model Management, or upload a transparent PNG."
            )
        if clean_coarse and not helper_available:
            raise RuntimeError("Coarse mesh cleanup requires Budget3D's TRELLIS helper runtime (.venv-trellis).")

        job.status = "preprocessing"
        job.progress = 0.02

        with tempfile.TemporaryDirectory(prefix="budget3d_d3d_") as tmp_str, log_path.open(
            "w", encoding="utf-8"
        ) as log_handle:
            tmp_dir = Path(tmp_str)
            worker_image = image_path
            worker_coarse = coarse_path

            # Step 1: Optional BiRefNet alpha cutout / coarse solid remesh via .venv-trellis
            if needs_bg_helper or clean_coarse:
                prep_args = ["prep"]
                if needs_bg_helper:
                    worker_image = tmp_dir / "reference_rgba.png"
                    prep_args += [
                        "--image-in",
                        str(image_path),
                        "--image-out",
                        str(worker_image),
                        "--remove-bg",
                    ]
                if clean_coarse:
                    worker_coarse = tmp_dir / "coarse_clean.glb"
                    prep_args += [
                        "--mesh-in",
                        str(coarse_path),
                        "--mesh-out",
                        str(worker_coarse),
                        "--clean-coarse",
                    ]
                _run_helper(job, prep_args, log_handle, tail)
                job.progress = 0.08

            # Step 2: Run Direct3D-V3 worker.py in its Python 3.12 .runtime
            use_post = helper_available and (target_faces > 0 or smooth_normals)
            raw_glb = tmp_dir / "refined_raw.glb"

            guidance_mode = str(p.get("guidance_mode", "cfg"))
            cfg = {
                "image": str(worker_image),
                "coarse_mesh": str(worker_coarse),
                "output": str(raw_glb),
                "resolution": resolution,
                "steps": steps,
                "guidance": float(p.get("guidance", 4.0)),
                "max_tokens": int(p.get("max_tokens", 150000)),
                "token_fit": str(p.get("token_fit", "shrink_to_fit")),
                "seed": int(p.get("seed", 42)),
                "model": str(models_dir),
                "dtype": "fp16",
                "offline": True,
                "use_alpha": True,
                "stage_mode": stage_mode,
                "attention_backend": "efficient",
                "accel_mode": str(p.get("accel_mode", "lossless")),
                "guidance_mode": guidance_mode,
                "fdg_high_scale": float(p.get("fdg_high_scale", 9.0 if guidance_mode == "fdg" else 6.0)),
                "surface_extraction": "dual_contouring" if p.get("sharp_edges", False) else "marching_cubes",
            }
            config_path = tmp_dir / "run.json"
            config_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

            cmd = [str(python_exe), "-u", str(worker_py), "--config", str(config_path)]
            log_handle.write(f"RUN {' '.join(cmd)}\n")
            log_handle.flush()

            proc = start_worker(
                cmd,
                cwd=str(d3d_dir),
                env=_subprocess_env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            job._proc = proc

            total_steps = max(len(stages) * steps, 1)
            raw_triangles = None
            peak_vram_gb = 0.0
            peak_ram_gb = 0.0
            tri_re = re.compile(r"Completed:\s+(\d+)\s+vertices,\s+(\d+)\s+triangles")

            try:
                if job._cancel.is_set():
                    return
                for line in proc.stdout:
                    log_handle.write(line)
                    log_handle.flush()
                    if job._cancel.is_set():
                        break
                    s = line.strip()
                    if not s:
                        continue
                    if s.startswith("STAGE "):
                        lower = s.lower()
                        if "voxelize" in lower or "load checkpoint" in lower:
                            job.status = "preprocessing"
                            job.progress = max(job.progress, 0.10)
                        elif "sampling" in lower:
                            job.status = "sampling"
                            job.progress = max(job.progress, 0.14)
                        elif "marching cubes" in lower or "dual contouring" in lower:
                            job.status = "decoding"
                            job.progress = max(job.progress, 0.80)
                    elif s.startswith("PROGRESS "):
                        parts = s.split()
                        if len(parts) >= 4:
                            try:
                                stage_id = int(parts[1])
                                done = min(int(parts[2]), steps)
                                idx = stages.index(stage_id) if stage_id in stages else 0
                                frac = (idx * steps + done) / total_steps
                                job.status = "sampling"
                                job.progress = max(job.progress, 0.14 + 0.65 * frac)
                            except ValueError:
                                pass
                    elif s.startswith("PROFILE "):
                        try:
                            prof = json.loads(s.removeprefix("PROFILE "))
                            peak_vram_gb = max(
                                peak_vram_gb, float(prof.get("gpu_allocated_peak_mib", 0.0)) / 1024.0
                            )
                            peak_ram_gb = max(
                                peak_ram_gb, float(prof.get("worker_rss_peak_mib", 0.0)) / 1024.0
                            )
                        except ValueError:
                            pass
                    else:
                        m = tri_re.search(s)
                        if m:
                            raw_triangles = int(m.group(2))
                        tail.append(s)

                code = proc.wait()
                log_handle.write(f"\nWORKER_EXIT {code} (0x{code & 0xFFFFFFFF:08X})\n")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                if proc.stdout is not None:
                    proc.stdout.close()
                job._proc = None

            if job._cancel.is_set():
                return
            if code != 0 or not raw_glb.is_file():
                raise RuntimeError(
                    f"Direct3D-V3 worker failed (exit {code}).\n"
                    + "\n".join(tail)
                    + f"\nLog: {log_path}"
                )

            # Step 3: Optional decimation & smooth normals -> final GLB
            final_triangles = raw_triangles
            if use_post:
                job.status = "exporting"
                job.progress = max(job.progress, 0.88)
                post_args = [
                    "post",
                    "--mesh-in",
                    str(raw_glb),
                    "--mesh-out",
                    str(output),
                    "--target-faces",
                    str(target_faces),
                ]
                if smooth_normals:
                    post_args.append("--smooth-normals")
                post_res = _run_helper(job, post_args, log_handle, tail)
                raw_triangles = post_res.get("raw_triangles", raw_triangles)
                final_triangles = post_res.get("triangles", final_triangles)
            else:
                partial_out = output.with_suffix(".glb.partial")
                shutil.move(str(raw_glb), str(partial_out))
                partial_out.replace(output)

        if not output.is_file():
            raise RuntimeError("Direct3D-V3 produced no GLB output.")

        info = {
            "engine": "direct3d_v3",
            "resolution": resolution,
            "stage_mode": stage_mode,
            "steps": steps,
            "guidance": float(p.get("guidance", 4.0)),
            "guidance_mode": str(p.get("guidance_mode", "cfg")),
            "accel_mode": str(p.get("accel_mode", "lossless")),
            "max_tokens": int(p.get("max_tokens", 150000)),
            "sharp_edges": bool(p.get("sharp_edges", False)),
            "clean_coarse": clean_coarse,
            "smooth_normals": smooth_normals,
            "remove_bg": remove_bg,
            "seed": int(p.get("seed", 42)),
            "raw_triangles": raw_triangles,
            "triangles": final_triangles,
            "coarse_name": p.get("coarse_name"),
            "has_color_image": bool(p.get("has_color_image", False)),
            "has_clay_image": bool(p.get("has_clay_image", False)),
            "refinement_image_source": p.get("refinement_image_source", "color"),
            "seconds": round(time.monotonic() - started, 1),
            "peak_vram_gb": round(peak_vram_gb, 2),
            "peak_process_ram_gb": round(peak_ram_gb, 2),
        }
        output.with_suffix(".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        job.output_path = output
        job.progress = 1.0
        job.status = "done"
    except Exception as exc:  # noqa: BLE001
        if not job._cancel.is_set():
            job.error = str(exc)
            job.status = "error"
    finally:
        if job._proc is not None and job._proc.poll() is None:
            job._proc.kill()
            job._proc.wait()
        if job._cancel.is_set():
            job.status, job.error = "error", "cancelled"
        if acquired:
            GPU_LOCK.release()


def start_job(job) -> None:
    threading.Thread(target=run, args=(job,), daemon=True).start()
