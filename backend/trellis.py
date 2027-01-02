"""Launch TRELLIS.2 / Pixal3D / VecShape in its own environment, sharing Budget3D's GPU queue."""
import json
import os
import subprocess
import threading
from collections import deque
from pathlib import Path

import runtime_env
import storage_paths as storage
import vecshape_engine
from worker_process import start_worker

ROOT = Path(os.environ.get("BUDGET3D_TRELLIS_ROOT", Path(__file__).resolve().parents[1]))
PYTHON = runtime_env.worker_python(
    ROOT, ROOT / "mesh-python/python.exe", ROOT / "backend/.venv-trellis/Scripts/python.exe")
MODELS = storage.mesh_models(ROOT)
GLB_ENGINES = ("trellis2", "pixal3d", "pixal3d_multiview", "vecshape")

COMMON_WEIGHTS = [
    "vae/budget3d_trellis_shape_vae.safetensors",
    "vae/budget3d_trellis_texture_vae.safetensors",
    "clip_vision/dino_v3_L_naf_fp32.safetensors",
]
ENGINE_WEIGHTS = {
    "trellis2": COMMON_WEIGHTS + [
        "diffusion_models/budget3d_trellis_shape_bf16.safetensors",
        "diffusion_models/budget3d_trellis_texture_512_bf16.safetensors",
        "diffusion_models/budget3d_trellis_texture_1024_bf16.safetensors",
    ],
    "pixal3d": COMMON_WEIGHTS + [
        "diffusion_models/pixal3d_int8_convrot.safetensors",
    ],
    "pixal3d_multiview": COMMON_WEIGHTS + [
        "diffusion_models/pixal3d_multiview_int8_convrot.safetensors",
    ],
}
REQUIRED = ENGINE_WEIGHTS["trellis2"]
BIREFNET_WEIGHT = "background_removal/birefnet.safetensors"


def engine_status(engine="trellis2"):
    if engine == "vecshape":
        return vecshape_engine.status(PYTHON)
    weights = ENGINE_WEIGHTS.get(engine)
    if weights is None:
        raise ValueError(f"Unknown engine: {engine}")
    missing = [name for name in weights if not (MODELS / name).exists()]
    runtime_ready = PYTHON.exists() and (ROOT / "backend/.trellis-ready.json").exists()
    is_pixal = engine in ("pixal3d", "pixal3d_multiview")
    return {
        "ready": runtime_ready and not missing,
        "runtime_ready": runtime_ready,
        "missing_weights": missing,
        "bg_removal_ready": (MODELS / BIREFNET_WEIGHT).exists(),
        "resolutions": [512, 1024, 1536] if is_pixal else [512, 1024],
        "texture_sizes": [1024, 2048, 4096],
        "precision": "int8_convrot" if is_pixal else "bf16",
        "local_weights": str(MODELS),
    }


def status():
    return engine_status("trellis2")


def worker_failure(code, tail, log):
    native_code = code & 0xFFFFFFFF
    if native_code == 0xC0000005:
        detail = "PyTorch native access violation"
    elif code == 0:
        detail = "No GLB output was produced"
    else:
        detail = "Worker exited unexpectedly"
    return (f"TRELLIS failed: {detail} (exit {code}, 0x{native_code:08X}).\n"
            + "\n".join(tail) + f"\nLog: {log}")


def run(job):
    from pipeline import GPU_LOCK
    acquired = False
    tail = deque(maxlen=16)
    output = Path(job.params.get("_output_dir", storage.storage_path("outputs", ROOT / "outputs"))) / f"{job.job_id}.glb"
    log = output.with_suffix(".log")
    partial = output.with_suffix(".glb.partial")
    had_partial = partial.exists()
    try:
        while not job._cancel.is_set():
            if GPU_LOCK.acquire(timeout=.25):
                acquired = True
                break
        if job._cancel.is_set():
            return
        p = job.params
        engine = p.get("engine", "trellis2")
        output.parent.mkdir(parents=True, exist_ok=True)
        if engine == "vecshape":
            cmd = [str(PYTHON), "-B", "-u", "-X", "utf8", str(ROOT / "backend/vecshape_worker.py"),
                   "--image", p["image_path"], "--output", str(output),
                   "--seed", str(p["seed"]), "--steps", str(p["steps"]),
                   "--target-faces", str(p["target_faces"]), "--latents", str(p["latents"]),
                   "--guidance", str(p["guidance"]), "--remove-bg" if p["remove_bg"] else "--no-remove-bg"]
        else:
            cmd = [str(PYTHON), "-u", "-X", "utf8", "-X", "faulthandler", str(ROOT / "backend/trellis_worker.py"),
                   "--engine", engine, "--output", str(output),
                   "--resolution", str(p["resolution"]), "--texture-size", str(p["texture_size"]),
                   "--seed", str(p["seed"]), "--steps", str(p["steps"]),
                   "--target-faces", str(p["target_faces"]), "--offload" if p["offload"] else "--no-offload",
                   "--remove-bg" if p.get("remove_bg", False) else "--no-remove-bg",
                   "--smooth-normals" if p.get("smooth_normals", True) else "--no-smooth-normals",
                   "--clean-surface" if p.get("clean_surface", True) else "--no-clean-surface"]
            if p.get("fov") is not None:
                cmd += ["--fov", str(p["fov"])]
            if engine == "pixal3d_multiview":
                for view, path in p.get("view_paths", {}).items():
                    if path:
                        cmd += [f"--{view}", path]
            else:
                cmd += ["--image", p["image_path"]]
        env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONPATH": "", "HF_HUB_OFFLINE": "1"}
        job.status = "preprocessing"
        with log.open("w", encoding="utf-8") as handle:
            job._proc = start_worker(
                cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if job._cancel.is_set():
                return
            for line in job._proc.stdout:
                handle.write(line)
                handle.flush()
                if job._cancel.is_set():
                    break
                if line.startswith("TRELLIS_EVENT "):
                    event = json.loads(line.removeprefix("TRELLIS_EVENT "))
                    if event["status"] != "done":
                        job.status = event["status"]
                    job.progress = max(job.progress, event["progress"])
                else:
                    tail.append(line.strip())
            code = job._proc.wait()
            handle.write(f"\nWORKER_EXIT {code} (0x{code & 0xFFFFFFFF:08X})\n")
        if job._cancel.is_set():
            return
        if code != 0 or not output.exists():
            detail = worker_failure(code, tail, log)
            if engine == "vecshape":
                detail = detail.replace("TRELLIS failed", "VecShape failed")
                if "out of memory" in detail.lower():
                    detail = "GPU memory exhausted. Close other GPU apps and retry.\n" + detail
            raise RuntimeError(detail)
        job.output_path = output
        job.progress = 1
        job.status = "done"
    except Exception as exc:
        job.error = str(exc)
        job.status = "error"
    finally:
        proc = job._proc
        try:
            if proc is not None:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                proc.stdout.close()
                if job.status != "done" and not had_partial:
                    try:
                        partial.unlink(missing_ok=True)
                    except OSError as exc:
                        print(f"Could not remove incomplete mesh: {exc}")
        finally:
            job._proc = None
            if job._cancel.is_set():
                job.status, job.error = "error", "cancelled"
            if acquired:
                GPU_LOCK.release()


def start_job(job):
    threading.Thread(target=run, args=(job,), daemon=True).start()
