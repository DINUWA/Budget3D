"""Asynchronous mesh workers, content-addressed cache and cancellable GPU queue."""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pipeline
import runtime_env

QUALITY = ("draft", "standard", "high")
TEXTURE_SIZES = (1024, 2048, 4096)
TERMINAL = ("done", "error", "cancelled")


def worker_script():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "mesh_worker" / "mesh_export.py"
    return Path(__file__).with_name("mesh_export.py")


def worker_python():
    if getattr(sys, "frozen", False):
        root = Path(__file__).resolve().parent.parent
        return runtime_env.worker_python(root, root / "backend/.venv/Scripts/python.exe")
    return Path(sys.executable)


@dataclass
class ExportJob:
    export_id: str
    source: Path
    destination: Path
    settings: dict
    status: str = "queued"
    stage: str = "queued"
    progress: float = 0
    message: str = "Waiting for GPU"
    error: str | None = None
    info: dict = field(default_factory=dict)
    cancelled: threading.Event = field(default_factory=threading.Event, repr=False)
    process: subprocess.Popen | None = field(default=None, repr=False)

    def snapshot(self):
        return {"export_id": self.export_id, "status": self.status, "stage": self.stage,
                "progress": self.progress, "message": self.message, "error": self.error,
                "settings": self.settings, "info": self.info}


class ExportManager:
    def __init__(self, root):
        self.root = Path(root)
        self.jobs = {}
        self.lock = threading.Lock()

    def start(self, source, settings, root=None):
        source = Path(source)
        if settings.get("quality") not in QUALITY or settings.get("texture_size") not in TEXTURE_SIZES:
            raise ValueError("Invalid quality or texture size")
        if settings.get("format") not in ("glb", "obj"):
            raise ValueError("Format must be glb or obj")
        if not 1000 <= settings.get("target_faces", 0) <= 200000:
            raise ValueError("Target faces must be 1000–200000")
        digest = hashlib.sha256(json.dumps(settings, sort_keys=True).encode())
        with source.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        # Cache changes whenever any worker implementation changes.
        script = worker_script()
        for name in ("mesh_export.py", "splat_render.py", "texture_bake.py"):
            digest.update((script.parent / name).read_bytes())
        key = digest.hexdigest()[:32]
        base = Path(root) if root is not None else self.root
        destination = base / key / ("model.glb" if settings["format"] == "glb" else "model.zip")
        with self.lock:
            existing = self.jobs.get(key)
            if existing and existing.status not in ("error", "cancelled"):
                if existing.status != "done" or existing.destination.exists():
                    return existing
            job = ExportJob(key, source, destination, dict(settings))
            manifest = destination.with_suffix(".json")
            if destination.exists() and manifest.exists():
                try:
                    job.info = json.loads(manifest.read_text(encoding="utf-8"))
                    job.status = job.stage = "done"; job.progress = 1; job.message = "Export ready (cached)"
                except (ValueError, OSError):
                    pass
            self.jobs[key] = job
            if job.status != "done":
                threading.Thread(target=self._run, args=(job,), daemon=True).start()
            return job

    def cancel(self, job):
        with self.lock:
            if job.status in TERMINAL:
                return
            job.cancelled.set()
            if job.process and job.process.poll() is None:
                job.process.kill()
            job.status = job.stage = "cancelled"; job.message = "Export cancelled"

    def shutdown(self):
        for job in list(self.jobs.values()):
            self.cancel(job)

    def _run(self, job):
        acquired = False
        try:
            while not job.cancelled.is_set():
                if pipeline.GPU_LOCK.acquire(timeout=.25):
                    acquired = True
                    break
            if job.cancelled.is_set():
                return
            job.destination.parent.mkdir(parents=True, exist_ok=True)
            settings = job.settings
            cmd = [str(worker_python()), "-X", "utf8", str(worker_script()),
                   str(job.source), str(job.destination), "--quality", settings["quality"],
                   "--texture-size", str(settings["texture_size"]), "--target-faces", str(settings["target_faces"])]
            job.status = "running"
            job.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            # Cancellation may arrive between the pre-spawn check and Popen.
            if job.cancelled.is_set():
                job.process.kill()
            tail = deque(maxlen=12)
            for line in job.process.stdout:
                tail.append(line.strip())
                try:
                    update = json.loads(line)
                except ValueError:
                    continue
                if job.cancelled.is_set():
                    continue
                if "info" in update:
                    job.info = update["info"]
                elif "stage" in update:
                    job.stage = update["stage"]
                    job.progress = min(float(update["progress"]), .99)
                    job.message = update["message"]
            code = job.process.wait()
            if job.cancelled.is_set():
                return
            if code or not job.destination.exists() or not job.info:
                raise RuntimeError("\n".join(tail) or f"Mesh worker exited with code {code}")
            with self.lock:
                if job.cancelled.is_set():
                    return
                manifest = job.destination.with_suffix(".json")
                temp = manifest.with_suffix(".json.tmp")
                temp.write_text(json.dumps(job.info, indent=2), encoding="utf-8")
                temp.replace(manifest)
                job.progress = 1; job.stage = job.status = "done"; job.message = "Export ready"
        except Exception as exc:
            if not job.cancelled.is_set():
                job.status = job.stage = "error"; job.error = str(exc); job.message = "Export failed"
        finally:
            if job.process and job.process.poll() is None:
                job.process.kill(); job.process.wait()
            if job.cancelled.is_set():
                job.status = job.stage = "cancelled"; job.message = "Export cancelled"
            # Remove only worker-created temporary directories inside this cache key.
            if acquired:
                try:
                    parent = job.destination.parent.resolve()
                    for temporary in parent.glob("mesh-*"):
                        if temporary.is_dir() and temporary.resolve().parent == parent:
                            shutil.rmtree(temporary, ignore_errors=True)
                finally:
                    pipeline.GPU_LOCK.release()
