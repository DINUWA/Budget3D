"""Wraps the official Budget3D sampling script as a subprocess.

Runs:
  python scripts/sample.py --ckpt weights/budget3d_idol.safetensors
        --image photo.jpg --budget 0.5 [--turbo] [--mode real] [--fast]
        --out photo.ply

from the cloned repo in third_party/Budget3D, streaming its stdout so the
API can report stage progress.

After sampling finishes the raw .ply is rotated 180 ° about Z so the model
stands upright (Y-up) in three.js / glTF / Blender — see ply_transform.py.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import tempfile
import re
from dataclasses import dataclass, field
from pathlib import Path

import runtime_env
import storage_paths as storage
from worker_process import start_worker

REPO_DIR = Path(__file__).resolve().parent.parent / "third_party" / "Budget3D"
WEIGHTS_DIR = storage.IDOL

CKPT = {
    "idol": WEIGHTS_DIR / "budget3d_idol.safetensors",
    "turbo": WEIGHTS_DIR / "budget3d_idol_turbo.safetensors",
}

# Rough weight of each stage for progress reporting.
STAGES = [("preprocessing", 0.05), ("sampling", 0.80), ("decoding", 0.10), ("done", 0.05)]
GPU_LOCK = threading.Lock()  # generation and export must not compete for VRAM


@dataclass
class Job:
    job_id: str
    params: dict
    status: str = "queued"          # queued|preprocessing|sampling|decoding|done|error
    progress: float = 0.0
    error: str | None = None
    output_path: Path | None = None
    _proc: subprocess.Popen | None = field(default=None, repr=False)
    _publish: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    def snapshot(self) -> dict:
        engine = self.params.get("engine", "budget3d")
        result_format = "ply"
        if engine in ("trellis2", "pixal3d", "pixal3d_multiview", "vecshape", "direct3d_v3", "ultratex"):
            result_format = "glb"
        elif engine == "ideogram":
            result_format = "png"
        return {
            "job_id": self.job_id,
            "status": self.status,
            "progress": round(self.progress, 3),
            "error": self.error,
            "result_ready": self.status == "done",
            "engine": engine,
            "result_format": result_format,
            "settings": {k: v for k, v in self.params.items()
                         if k not in ("image_path", "view_paths") and not k.startswith("_")},
        }


def _set_stage(job: Job, stage: str, base: float):
    job.status = stage
    job.progress = max(job.progress, base)


def _attempt(job, cmd):
    _set_stage(job, "preprocessing", 0.03)
    proc = start_worker(
        cmd, cwd=REPO_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    job._proc = proc
    try:
        # A cancellation during Popen must not wait for the first output line.
        if job._cancel.is_set():
            raise RuntimeError("Cancelled")
        oom = _read_progress(job, cmd, proc.stdout)
        return proc.wait(), oom
    except BaseException:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        raise
    finally:
        job._proc = None
        if hasattr(proc.stdout, "close"):
            proc.stdout.close()


def _read_progress(job, cmd, lines):
    step_re = re.compile(r"step\s+(\d+)\s*/\s*(\d+)", re.I)
    stage = "preprocessing"
    oom = False
    for line in lines:
        peak = re.search(r": peak ([0-9]+(?:[.][0-9]+)?) MiB allocated, ([0-9]+(?:[.][0-9]+)?) MiB reserved", line)
        if peak:
            for key, value in zip(("peak_allocated_mib", "peak_reserved_mib"), peak.groups()):
                job.params[key] = max(job.params.get(key, 0), float(value))
        if line.startswith("GPU headroom low, switching image encoders to CPU"):
            job.params["cpu_encoder"] = True
            if "--cpu-encoder" not in cmd:
                cmd.append("--cpu-encoder")
        if re.search(r"(?:CUDA|HIP) out of memory|torch(?:[.]cuda)?[.]OutOfMemoryError", line, re.I):
            oom = True
        if job._cancel.is_set():
            raise RuntimeError("Cancelled")
        line = line.strip()
        print(f"[budget3d {job.job_id}] {line}")
        if ("sample" in line.lower() or "loaded" in line.lower()
                or "euler" in line.lower() or "diffus" in line.lower()):
            stage = "sampling"
            _set_stage(job, "sampling", 0.10)
        m = step_re.search(line)
        if m and stage == "sampling":
            cur, total = int(m.group(1)), int(m.group(2))
            _set_stage(job, "sampling", 0.10 + 0.72 * cur / max(total, 1))
        if "decod" in line.lower() or "gaussian" in line.lower() or "splat" in line.lower():
            _set_stage(job, "decoding", 0.85)
        if "render" in line.lower() or "orbit" in line.lower():
            _set_stage(job, "decoding", 0.92)

    return oom


def run_with_recovery(job, cmd, *, staged=None):
    """Retry only GPU exhaustion, in a fresh process under the same GPU lock."""
    for attempt in range(2):
        if job._cancel.is_set():
            raise RuntimeError("Cancelled")
        if attempt and staged is not None:
            # Only clear the failed attempt inside this job's private workspace.
            staged.unlink(missing_ok=True)
            staged.with_name(staged.stem + "_input.png").unlink(missing_ok=True)
        code, oom = _attempt(job, cmd)
        if job._cancel.is_set():
            raise RuntimeError("Cancelled")
        if not code:
            return
        if not oom:
            raise RuntimeError(f"Sampler exited with code {code}")
        if attempt:
            raise RuntimeError("GPU memory exhausted after retry. Close GPU apps or reduce the token budget.")

        params = job.params
        cmd = [arg for arg in cmd if arg != "--fast"]
        if "--cpu-encoder" in cmd:
            budget = float(params["budget"])
            if budget <= 0.0625:
                raise RuntimeError("GPU memory exhausted at minimum token budget with CPU encoding.")
            params["requested_budget"] = budget
            params["budget"] = max(0.0625, budget / 2)
            cmd[cmd.index("--budget") + 1] = str(params["budget"])
        else:
            cmd.append("--cpu-encoder")
        cmd[3] = str(Path(__file__).with_name("sequential_sample.py"))
        if "--precision" not in cmd:
            cmd.extend(["--precision", params.get("precision", "fp32")])
        params.update(cpu_encoder=True, sequential=True, fast=False, memory_retry=True)
        job.progress = 0.0
        print(f"[budget3d {job.job_id}] GPU memory exhausted, retrying with CPU encoding")


def _run(job: Job):
    acquired = False
    try:
        while not job._cancel.is_set():
            if GPU_LOCK.acquire(timeout=0.25):
                acquired = True
                break
        if job._cancel.is_set():
            raise RuntimeError("Cancelled")
        params = job.params
        model = CKPT["turbo"] if params.get("model") == "turbo" else CKPT["idol"]
        if not model.exists():
            raise FileNotFoundError(
                f"Checkpoint not found: {model}. Install the model in Model Management.")

        out_path = Path(params.get("_output_dir", storage.OUTPUTS)) / f"{job.job_id}.ply"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if getattr(sys, "frozen", False):
            project = REPO_DIR.parent.parent
            sampler_python = runtime_env.worker_python(
                project, project / "backend/.venv/Scripts/python.exe")
        else:
            sampler_python = Path(sys.executable)
        cmd = [
            str(sampler_python),
            "-X", "utf8",
            "scripts/sample.py",
            "--ckpt", str(model),
            "--image", params["image_path"],
            "--budget", str(params.get("budget", 0.5)),
            "--out", str(out_path),
        ]
        if params.get("model") == "turbo":
            cmd.append("--turbo")
        if params.get("mode") == "real":
            cmd += ["--mode", "real"]
        if params.get("fast", True):
            cmd.append("--fast")
        if params.get("seed") is not None:
            cmd += ["--seed", str(params["seed"])]

        if (WEIGHTS_DIR / "idol/config.json").is_file():
            cmd[3] = str(Path(__file__).with_name("managed_sample.py"))
            if params.get("model") == "turbo":
                cmd += ["--lora", str(WEIGHTS_DIR / "idol_turbo_lora.safetensors")]
        if params.get("sequential"):
            from runtime_policy import select_runtime
            active, interpreter = select_runtime()
            if active and active["runtime"] == "ROCm":
                cmd.extend(["--hip-index", str(active["device_index"])])
            cmd[0] = interpreter or cmd[0]
            cmd[3] = str(Path(__file__).with_name("sequential_sample.py"))
            cmd += ["--precision", params["precision"]]
        if params.get("cpu_encoder"):
            cmd.append("--cpu-encoder")
        # Restart recovery scans top-level PLY files. Keep partial writes private.
        with tempfile.TemporaryDirectory(prefix=".idol-", dir=out_path.parent) as temp:
            staged = Path(temp) / out_path.name
            cmd[cmd.index("--out") + 1] = str(staged)
            run_with_recovery(job, cmd, staged=staged)
            if job._cancel.is_set():
                raise RuntimeError("Cancelled")
            if not staged.is_file() or not staged.stat().st_size:
                raise RuntimeError("sample.py finished but no .ply was produced")
            import ply_transform
            ply_transform.make_y_up(staged)
            with job._publish:
                if job._cancel.is_set():
                    raise RuntimeError("Cancelled")
                staged.replace(out_path)
                job.output_path = out_path
                prepared = staged.with_name(staged.stem + "_input.png")
                if prepared.is_file():
                    try:
                        prepared.replace(out_path.with_name(prepared.name))
                    except OSError as exc:
                        print(f"[budget3d {job.job_id}] Input preview unavailable: {exc}")
                _set_stage(job, "done", 1.0)

        try:
            import json
            meta = {
                "engine": "budget3d",
                **{k: v for k, v in params.items() if k not in ("image_path", "view_paths") and not k.startswith("_")},
            }
            out_path.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            print(f"[budget3d {job.job_id}] WARNING: metadata write failed: {exc}")
    except Exception as exc:  # noqa: BLE001
        if job._cancel.is_set():
            job.status = "error"
            job.error = "cancelled"
        else:
            job.status = "error"
            job.error = str(exc)
    finally:
        if acquired:
            GPU_LOCK.release()


def start_job(job: Job):
    threading.Thread(target=_run, args=(job,), daemon=True).start()


def cancel_job(job: Job):
    with job._publish:
        if job.status in ("done", "error", "cancelled"):
            return
        job._cancel.set()
        proc = job._proc
    if proc is not None and proc.poll() is None:
        proc.kill()
