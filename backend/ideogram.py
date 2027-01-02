"""Run local Ideogram jobs in the same GPU queue as the 3D engines."""
import json
import os
import shutil
import subprocess
import threading
from collections import deque
from pathlib import Path

import runtime_env
import storage_paths as storage
from pipeline import GPU_LOCK

ROOT = Path(os.environ.get("BUDGET3D_TRELLIS_ROOT", storage.RUNTIME))
COMFY = ROOT / "third_party/ComfyUI-Ideogram"
WORKER = Path(__file__).resolve().parent / "ideogram_worker.py"
PYTHON = runtime_env.worker_python(
    ROOT, ROOT / "mesh-python/python.exe", ROOT / "backend/.venv-trellis/Scripts/python.exe")
FILENAMES = {
    "encoder": ("text_encoders", "qwen3vl_8b_int8_convrot.safetensors"),
    "diffusion": ("diffusion_models", "ideogram_4.6_int8_convrot.safetensors"),
    "vae": ("vae", "flux2-vae.safetensors"),
    "lora": ("loras", "qwen3vl_8b_ideogram_4.6_magic_prompt_lora_bf16.safetensors"),
}


def model_paths():
    directory = (storage.MODELS or ROOT / "models") / "ideogram"
    paths = {}
    for key, (folder, filename) in FILENAMES.items():
        flat = directory / filename
        paths[key] = flat if flat.is_file() else directory / folder / filename
    return paths


def status():
    paths = model_paths()
    missing = [path.name for key, path in paths.items() if key != "lora" and not path.is_file()]
    runtime_ready = PYTHON.is_file() and all((COMFY / path).is_file() for path in (
        "comfy_extras/nodes_ideogram4.py",
        ".python-deps/comfy_kitchen/__init__.py",
        ".python-deps/comfy_aimdo/control.py",
    ))
    if not runtime_ready:
        reason = "Ideogram runtime is missing. Run scripts/setup_ideogram.ps1."
    elif missing:
        reason = "Missing Ideogram weights: " + ", ".join(missing)
    else:
        reason = None
    return {
        "name": "Ideogram 4.6 Dev",
        "ready": reason is None,
        "error": reason,
        "magic_prompt": runtime_ready and paths["lora"].is_file(),
    }


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    if os.name == "nt":
        # A Windows venv launcher can have a child that owns the CUDA context.
        subprocess.run(["taskkill.exe", "/pid", str(process.pid), "/t", "/f"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    if process.poll() is None:
        process.kill()


def cancel_job(job):
    job._cancel.set()
    stop_process(job._proc)


def run(job, output):
    acquired = False
    process = None
    tail = deque(maxlen=10)
    temp_output = output.with_suffix(".tmp")
    request_path = output.with_suffix(".request.json")
    log_path = output.with_suffix(".log")
    try:
        while not job._cancel.is_set():
            if GPU_LOCK.acquire(timeout=0.25):
                acquired = True
                break
        if job._cancel.is_set():
            return

        output.parent.mkdir(parents=True, exist_ok=True)
        request_path.write_text(json.dumps({
            **job.params, "output": str(temp_output),
            "weights": {key: str(path) for key, path in model_paths().items()},
        }), encoding="utf-8")
        env = {**os.environ, "BUDGET3D_TRELLIS_ROOT": str(ROOT),
               "PYTHONNOUSERSITE": "1", "PYTHONPATH": "",
               "HF_HUB_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false"}
        command = [str(PYTHON), "-B", "-u", "-X", "utf8", "-X", "faulthandler",
                   str(WORKER), str(request_path)]
        job.status = "preprocessing"
        with log_path.open("w", encoding="utf-8") as log:
            process = job._proc = subprocess.Popen(
                command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if job._cancel.is_set():
                stop_process(process)
            with process.stdout:
                for line in process.stdout:
                    log.write(line)
                    log.flush()
                    if line.startswith("IDEOGRAM_EVENT "):
                        event = json.loads(line.removeprefix("IDEOGRAM_EVENT "))
                        job.status = event["status"]
                        job.progress = event["progress"]
                    elif line.strip():
                        tail.append(line.strip())
            code = process.wait()

        if job._cancel.is_set():
            return
        if code != 0 or not temp_output.is_file():
            raise RuntimeError(f"Ideogram failed (exit {code}). " + "\n".join(tail))
        if job.params.get("_save_asset"):
            output.with_suffix(".json").write_text(json.dumps({
                key: value for key, value in job.params.items() if not key.startswith("_")
            }), encoding="utf-8")
        temp_output.replace(output)
        job.output_path = output
        job.progress = 1.0
        job.status = "done"
    except Exception as exc:
        job.error = str(exc)
        job.status = "error"
    finally:
        stop_process(process)
        if process is not None:
            process.wait()
        job._proc = None
        if job._cancel.is_set():
            job.status = "cancelled"
        if acquired:
            GPU_LOCK.release()
        request_path.unlink(missing_ok=True)
        temp_output.unlink(missing_ok=True)
        cleanup_dir = job.params.get("_cleanup_dir")
        if cleanup_dir and job.status != "done":
            shutil.rmtree(cleanup_dir, ignore_errors=True)


def start_job(job, output):
    threading.Thread(target=run, args=(job, output), daemon=True).start()
