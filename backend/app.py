"""Budget3D Studio backend - FastAPI service.

Runs on 127.0.0.1:8642 and is consumed by the Electron/React frontend.
Endpoints:
  GET    /api/health          - backend + CUDA + weights status
  GET    /api/gpu             - GPU name, VRAM, recommended quality preset
  POST   /api/generate        - multipart image + params -> job_id
  GET    /api/jobs/{job_id}   - job status/progress
  DELETE /api/jobs/{job_id}   - cancel/remove job
  GET    /api/results/{job_id}.ply - the generated 3D model
  POST   /api/exports - start a multi-view TSDF + UV export
  GET    /api/exports/{export_id} - export progress
  DELETE /api/exports/{export_id} - cancel an export
  GET    /api/exports/{export_id}/download - textured GLB or OBJ ZIP
"""

from __future__ import annotations

import sys
import os

# Windows redirected output otherwise uses the local code page. The sampler
# emits Unicode progress bars, which must not abort generation when logged.
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")

import subprocess
import time
import uuid
import random
import re
import shutil
import json
import tempfile
from pathlib import Path

import storage_paths as storage

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from typing import Literal

import direct3d
import gpu as gpu_mod
import ideogram
from runtime_policy import engine_plans
import model_manager
import pipeline as pipeline_mod
import trellis
import ultratex
from export_jobs import ExportManager

app = FastAPI(title="Budget3D Studio", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # local-only service; the Electron app is the client
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUTS_DIR = storage.OUTPUTS
UPLOADS_DIR = storage.UPLOADS
PROJECTS_DIR = storage.PROJECTS
JOBS: dict[str, pipeline_mod.Job] = {}
EXPORTS = ExportManager(OUTPUTS_DIR / "exports")

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_MODEL_EXTS = {".glb", ".ply"}
ALLOWED_REFINE_MESH_EXTS = {".glb", ".obj", ".ply"}
GLB_ENGINES = (*trellis.GLB_ENGINES, "direct3d_v3", "ultratex")
ASSET_MEDIA_TYPES = {
    ".glb": "model/gltf-binary",
    ".ply": "application/octet-stream",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


PROJECT_META_FILE = "project.json"
PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


def _slugify_project_name(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-_").lower()[:48]
    return slug or "project"


def _project_dir(project_id: str, *, must_exist: bool = True) -> Path:
    if not project_id or not PROJECT_ID_RE.match(project_id) or ".." in project_id:
        raise HTTPException(400, "Invalid project ID")
    base = PROJECTS_DIR.resolve()
    target = (base / project_id).resolve()
    if target.parent != base:
        raise HTTPException(400, "Invalid project path")
    if must_exist and not target.is_dir():
        raise HTTPException(404, "Project not found")
    return target


def _resolve_storage_dirs(project_id: str | None) -> tuple[Path, Path, str | None]:
    if not project_id:
        return OUTPUTS_DIR, UPLOADS_DIR, None
    proj_dir = _project_dir(project_id, must_exist=True)
    return proj_dir / "outputs", proj_dir / "uploads", proj_dir.name


def _touch_project(project_id: str | None) -> None:
    if not project_id:
        return
    try:
        proj_dir = _project_dir(project_id, must_exist=True)
        meta_path = proj_dir / PROJECT_META_FILE
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        if not isinstance(meta, dict):
            meta = {}
        meta["id"] = proj_dir.name
        meta.setdefault("name", proj_dir.name)
        meta.setdefault("created_at", proj_dir.stat().st_ctime)
        meta["updated_at"] = time.time()
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    except (HTTPException, OSError, ValueError):
        pass


def _asset_file_url(scope: str, filename: str, project_id: str | None = None) -> str:
    if project_id:
        return f"/api/projects/{project_id}/assets/file/{scope}/{filename}"
    return f"/api/assets/file/{scope}/{filename}"


def _find_preview_image(
    scope: str,
    path: Path,
    project_id: str | None = None,
) -> str | None:
    preview = path.with_name(f"{path.stem}_preview.png")
    if preview.is_file():
        return _asset_file_url(scope, preview.name, project_id)
    return None


def _read_project_entry(proj_dir: Path) -> dict | None:
    if not proj_dir.is_dir():
        return None
    meta_path = proj_dir / PROJECT_META_FILE
    meta = {}
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                meta = loaded
        except (ValueError, OSError):
            meta = {}
    stat = proj_dir.stat()
    out_dir = proj_dir / "outputs"
    up_dir = proj_dir / "uploads"
    assets = _list_assets_in(out_dir, up_dir, project_id=proj_dir.name, register_jobs=False)
    thumb_url = None
    for a in assets:
        if a.get("preview_url"):
            thumb_url = a["preview_url"]
            break
        if a["type"] == "image":
            thumb_url = a["url"]
            break
        if a.get("input_image_url"):
            thumb_url = a["input_image_url"]
            break
    latest_asset_ts = assets[0]["created_at"] if assets else 0
    updated_at = max(float(meta.get("updated_at") or 0), float(stat.st_mtime), float(latest_asset_ts))
    return {
        "id": proj_dir.name,
        "name": str(meta.get("name") or proj_dir.name),
        "created_at": float(meta.get("created_at") or stat.st_ctime),
        "updated_at": updated_at,
        "path": str(proj_dir),
        "asset_count": len(assets),
        "mesh_count": sum(1 for a in assets if a["type"] == "mesh"),
        "splat_count": sum(1 for a in assets if a["type"] == "splat"),
        "image_count": sum(1 for a in assets if a["type"] == "image"),
        "thumbnail_url": thumb_url,
    }


def _safe_asset_path(scope: str, filename: str, project_id: str | None = None) -> Path:
    if scope not in ("outputs", "uploads"):
        raise HTTPException(404, "Unknown asset scope")
    if not filename or "/" in filename or "\\" in filename or filename in (".", ".."):
        raise HTTPException(400, "Invalid filename")
    outputs_dir, uploads_dir, _ = _resolve_storage_dirs(project_id)
    base = (outputs_dir if scope == "outputs" else uploads_dir).resolve()
    target = (base / filename).resolve()
    if target.parent != base:
        raise HTTPException(400, "Invalid asset path")
    return target


def _read_json_meta(path: Path) -> dict:
    meta_path = path.with_suffix(".json")
    if not meta_path.exists():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def _find_input_image(
    stem: str,
    outputs_dir: Path | None = None,
    uploads_dir: Path | None = None,
    project_id: str | None = None,
) -> str | None:
    out_dir = outputs_dir or OUTPUTS_DIR
    up_dir = uploads_dir or UPLOADS_DIR
    if up_dir.exists():
        for ext in (".png", ".webp", ".jpg", ".jpeg"):
            direct = up_dir / f"{stem}{ext}"
            if direct.is_file():
                return _asset_file_url("uploads", direct.name, project_id)
            front = up_dir / f"{stem}_front{ext}"
            if front.is_file():
                return _asset_file_url("uploads", front.name, project_id)
    if out_dir.exists():
        legacy = out_dir / f"{stem}_input.png"
        if legacy.is_file():
            return _asset_file_url("outputs", legacy.name, project_id)
    return None


def _build_asset_entry(
    scope: str,
    path: Path,
    outputs_dir: Path | None = None,
    uploads_dir: Path | None = None,
    project_id: str | None = None,
) -> dict | None:
    ext = path.suffix.lower()
    if ext not in ASSET_MEDIA_TYPES:
        return None
    stat = path.stat()
    meta = _read_json_meta(path) if scope == "outputs" else {}
    file_url = _asset_file_url(scope, path.name, project_id)
    if ext in ALLOWED_IMAGE_EXTS:
        asset_type = "image"
        engine = meta.get("engine", "upload")
        if meta.get("kind") == "grey_clay":
            engine = "grey_clay"
        job_id = path.stem if meta.get("engine") == "ideogram" else None
        input_image_url = file_url
        preview_url = file_url
    else:
        asset_type = "mesh" if ext == ".glb" else "splat"
        engine = meta.get("engine") or (
            "upload" if scope == "uploads" else ("budget3d" if ext == ".ply" else "trellis2")
        )
        job_id = path.stem if scope == "outputs" else (f"upload_{path.stem}" if ext == ".ply" else None)
        input_image_url = (
            _find_input_image(path.stem, outputs_dir, uploads_dir, project_id)
            if scope == "outputs"
            else None
        )
        preview_url = _find_preview_image(scope, path, project_id)
    return {
        "id": f"{project_id}:{scope}:{path.name}" if project_id else f"{scope}:{path.name}",
        "project_id": project_id,
        "scope": scope,
        "filename": path.name,
        "name": path.stem,
        "type": asset_type,
        "format": ext.lstrip("."),
        "engine": engine,
        "job_id": job_id,
        "size_bytes": stat.st_size,
        "created_at": stat.st_mtime,
        "url": file_url,
        "preview_url": preview_url,
        "input_image_url": input_image_url,
        "settings": meta,
    }


def _restore_jobs_from_dir(outputs_dir: Path, project_id: str | None = None) -> None:
    if not outputs_dir.is_dir():
        return
    extra = {"_output_dir": str(outputs_dir)}
    if project_id:
        extra["_project_id"] = project_id
    for ply_path in sorted(outputs_dir.glob("*.ply")):
        job_id = ply_path.stem
        if job_id in JOBS:
            continue
        job = pipeline_mod.Job(job_id=job_id, params={"restored": True, **extra})
        job.status = "done"
        job.output_path = ply_path
        JOBS[job_id] = job
    for glb_path in sorted(outputs_dir.glob("*.glb")):
        metadata = glb_path.with_suffix(".json")
        if not metadata.exists():
            continue
        try:
            params = json.loads(metadata.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if params.get("engine") not in GLB_ENGINES:
            continue
        job = pipeline_mod.Job(job_id=glb_path.stem, params={**params, **extra})
        job.status, job.progress, job.output_path = "done", 1.0, glb_path
        JOBS[job.job_id] = job


def _restore_jobs() -> None:
    """Re-register previously generated results from root and project folders."""
    _restore_jobs_from_dir(OUTPUTS_DIR, project_id=None)
    if PROJECTS_DIR.is_dir():
        for proj_dir in sorted(PROJECTS_DIR.iterdir()):
            if proj_dir.is_dir() and PROJECT_ID_RE.match(proj_dir.name):
                _restore_jobs_from_dir(proj_dir / "outputs", project_id=proj_dir.name)


@app.on_event("startup")
def restore() -> None:
    _restore_jobs()


@app.on_event("shutdown")
def stop_workers():
    for job in list(JOBS.values()):
        if job.params.get("engine") == "ideogram" and job.status not in ("done", "error", "cancelled"):
            ideogram.cancel_job(job)
        elif job.params.get("engine") == "ultratex":
            pipeline_mod.cancel_job(job)
    EXPORTS.shutdown()


@app.get("/api/ready")
def ready():
    """Let the desktop load while the UI requests full GPU diagnostics."""
    from fastapi.responses import Response
    return Response(status_code=204, headers={
        "X-Budget3D-Instance": os.environ.get("BUDGET3D_INSTANCE", ""),
    })


@app.get("/api/health")
def health():
    g = gpu_mod.gpu_info()
    weights = {name: str(path.exists()) for name, path in pipeline_mod.CKPT.items()}
    repo_ok = pipeline_mod.REPO_DIR.exists()
    image_engine = ideogram.status()
    return {
        "ok": True,
        "cuda_available": g["available"] and g.get("runtime", "CUDA") == "CUDA",
        "gpu": {k: g[k] for k in ("name", "vram_gb", "recommended_preset")},
        "repo_ok": repo_ok,
        "weights_present": weights,
        "model_directory": str(storage.MODELS) if storage.MODELS else None,
        "engines": {
            "trellis2": trellis.status(),
            "vecshape": trellis.engine_status("vecshape"),
            "pixal3d": trellis.engine_status("pixal3d"),
            "pixal3d_multiview": trellis.engine_status("pixal3d_multiview"),
            "direct3d_v3": direct3d.status(),
            "ultratex": ultratex.status(),
            "image_gen": image_engine,
            "image_edit": {
                **image_engine,
                "prompt": direct3d.GREY_CLAY_PROMPT,
            },
        },
    }


@app.get("/api/gpu")
def gpu():
    return gpu_mod.gpu_info()


@app.post("/api/gpu/check")
def check_gpu(target: Literal["current", "gtx", "radeon"] = "current"):
    root = Path(__file__).resolve().parents[1]
    helper = root / "scripts/gpu_trial.py"
    if getattr(sys, "frozen", False) or not helper.is_file():
        raise HTTPException(503, "GPU checks require the standalone preview.")
    if not pipeline_mod.GPU_LOCK.acquire(blocking=False):
        raise HTTPException(409, "GPU busy. Wait for the current job to finish.")
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(helper), "--studio", str(root),
             "--target", target, "--stdout"],
            capture_output=True, check=True, timeout=420,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        report = json.loads(proc.stdout)
        if not isinstance(report, dict) or report.get("target") != target or "gpu" not in report:
            raise ValueError("Invalid probe result")
        return report
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "GPU check timed out. Check the driver and retry.") from None
    except (OSError, ValueError, subprocess.SubprocessError):
        raise HTTPException(503, "GPU check failed. Verify the installed runtime and driver.") from None
    finally:
        pipeline_mod.GPU_LOCK.release()


@app.post("/api/generate")
def generate(
    image: UploadFile | None = File(None),
    front: UploadFile | None = File(None),
    left: UploadFile | None = File(None),
    back: UploadFile | None = File(None),
    right: UploadFile | None = File(None),
    quality: str = Form("medium"),          # low | medium | high | custom
    budget: float = Form(0.5),              # token budget 0.0625..1.0
    seed: int | None = Form(None),
    mode: str = Form("product"),            # product | real
    fast: bool = Form(True),
    engine: Literal["budget3d", "trellis2", "pixal3d", "pixal3d_multiview", "vecshape"] = Form("budget3d"),
    latents: int = Form(4096),
    guidance: float = Form(5.0, ge=0, le=15),
    simplify: bool = Form(False),
    resolution: int = Form(1024),
    texture_size: int = Form(2048),
    offload: bool = Form(True),
    steps: int = Form(20, ge=1, le=50),
    target_faces: int = Form(200000, ge=0),  # 0 preserves the original mesh
    fov: float | None = Form(None, ge=1.0, le=170.0),
    remove_bg: bool = Form(False),
    smooth_normals: bool = Form(True),
    clean_surface: bool = Form(True),
    project_id: str | None = Form(None),
):
    outputs_dir, uploads_dir, resolved_project = _resolve_storage_dirs(project_id)
    g = gpu_mod.gpu_info()
    plan = engine_plans(g)[engine]
    if not plan["enabled"]:
        raise HTTPException(503, plan["reason"])
    if engine == "budget3d" and plan["sequential"]:
        fast = False
    if plan.get("force_offload"):
        offload = True

    if seed is None:
        seed = random.randint(0, 2_147_483_647)
    if fast and not gpu_mod.triton_available():
        fast = False
    # Resolve quality preset -> concrete parameters (user overrides win).
    preset = gpu_mod.PRESETS.get(quality)
    if quality == "custom" or preset is None:
        # Custom: pick the fastest model that fits the detected VRAM.
        model_name = "turbo" if (g["vram_gb"] or 0) < 8.5 else "idol"
        params = {
            "model": model_name,
            "budget": min(max(budget, 0.0625), 1.0),
            "steps": 5 if model_name == "turbo" else 50,
            "seed": seed, "mode": mode, "fast": fast,
        }
    else:
        params = {
            "model": preset["model"],
            "budget": preset["budget"],
            "steps": preset["steps"],
            "seed": seed, "mode": mode, "fast": fast,
        }

    is_glb = engine in trellis.GLB_ENGINES
    if engine == "vecshape":
        if latents not in (2048, 4096) or (simplify and 0 < target_faces < 10000):
            raise HTTPException(422, "VecShape needs 2048 or 4096 latents and at least 10000 target faces.")
        info = trellis.engine_status(engine)
        if not info["ready"]:
            raise HTTPException(503, "VecShape runtime or weights missing: " + ", ".join(info["missing_weights"]))
        if remove_bg and not info["bg_removal_ready"]:
            raise HTTPException(503, "BiRefNet is missing. Disable background removal or install BiRefNet.")
        params = dict(engine=engine, seed=seed, steps=steps, latents=latents, guidance=guidance,
                      target_faces=target_faces if simplify else 0, remove_bg=remove_bg, offload=True)
    elif is_glb:
        if 0 < target_faces < 1000:
            raise HTTPException(422, "Use 0 for the original mesh or at least 1000 target faces.")
        allowed_res = (512, 1024) if engine == "trellis2" else (512, 1024, 1536)
        if resolution not in allowed_res or texture_size not in (1024, 2048, 4096):
            raise HTTPException(422, f"Unsupported {engine} geometry resolution or texture size")
        engine_info = trellis.status() if engine == "trellis2" else trellis.engine_status(engine)
        if not engine_info["ready"]:
            raise HTTPException(503, f"{engine} runtime or weights are not ready.")
        if remove_bg and not engine_info.get("bg_removal_ready", True):
            raise HTTPException(503, "BiRefNet background removal model is not ready.")
        params = {"engine": engine, "resolution": resolution, "texture_size": texture_size,
                  "offload": offload, "steps": steps, "target_faces": target_faces,
                  "remove_bg": remove_bg, "smooth_normals": smooth_normals,
                  "clean_surface": clean_surface and target_faces != 0, "seed": seed}
        if fov is not None and engine != "trellis2":
            params["fov"] = fov
    elif g["vram_gb"] and not gpu_mod.can_run(g["vram_gb"], quality if quality != "custom" else "low"):
        raise HTTPException(
            400, f"Not enough VRAM ({g['vram_gb']} GB) for this quality setting.")

    if not is_glb:
        params.update(precision=plan["precision"], sequential=plan["sequential"],
                      cpu_encoder=plan["cpu_encoder"])
    job_id = uuid.uuid4().hex[:12]
    outputs_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    extra_params = {"_output_dir": str(outputs_dir), "_uploads_dir": str(uploads_dir)}
    if resolved_project:
        extra_params["_project_id"] = resolved_project
        _touch_project(resolved_project)

    if engine == "pixal3d_multiview":
        uploads = {name: up for name, up in (("front", front), ("left", left), ("back", back), ("right", right))
                   if up is not None}
        if not uploads:
            raise HTTPException(422, "pixal3d_multiview requires at least one view (front, left, back, right)")
        view_paths = {}
        for name, up in uploads.items():
            ext = Path(up.filename or f"{name}.png").suffix or ".png"
            dest = uploads_dir / f"{job_id}_{name}{ext}"
            with dest.open("wb") as f:
                shutil.copyfileobj(up.file, f)
            view_paths[name] = str(dest)
        params["views"] = list(view_paths.keys())
        extra_params["view_paths"] = view_paths
    else:
        if image is None:
            raise HTTPException(422, "image file is required")
        ext = Path(image.filename or "image.png").suffix or ".png"
        image_path = uploads_dir / f"{job_id}{ext}"
        with image_path.open("wb") as f:
            shutil.copyfileobj(image.file, f)
        extra_params["image_path"] = str(image_path)

    job = pipeline_mod.Job(job_id=job_id, params={**params, **extra_params})
    JOBS[job_id] = job
    if is_glb:
        trellis.start_job(job)
    else:
        pipeline_mod.start_job(job)
    return {"job_id": job_id, "params": params}


@app.post("/api/textures/generate")
def generate_texture(
    mesh: UploadFile = File(...),
    image: UploadFile = File(...),
    texture_size: int = Form(2048),
    steps: int = Form(4, ge=1, le=25),
    seed: int | None = Form(None, ge=0, le=2147483647),
    project_id: str | None = Form(None),
):
    outputs_dir, uploads_dir, resolved_project = _resolve_storage_dirs(project_id)
    ext = Path(image.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS or Path(mesh.filename or "").suffix.lower() != ".glb":
        raise HTTPException(400, "Select a GLB mesh and a PNG, JPEG or WebP reference.")
    if mesh.file.read(4) != b"glTF" or not image.file.read(1):
        raise HTTPException(400, "Invalid GLB or empty reference image.")
    mesh.file.seek(0)
    image.file.seek(0)
    if texture_size not in (1024, 2048, 4096):
        raise HTTPException(400, "Unsupported texture size.")
    missing = ultratex.status()["missing"]
    if missing:
        raise HTTPException(503, f"UltraTex is missing {missing[0]}")
    job_id = uuid.uuid4().hex[:12]
    extra = {"_output_dir": str(outputs_dir), "_uploads_dir": str(uploads_dir)}
    if resolved_project:
        extra["_project_id"] = resolved_project
        _touch_project(resolved_project)
    job = pipeline_mod.Job(job_id, dict(engine="ultratex", texture_size=texture_size,
                                        steps=steps, seed=random.randrange(2**31) if seed is None else seed,
                                        **extra))
    outputs_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=outputs_dir, prefix=".ultratex-"))
    try:
        inputs = work / "input"
        (inputs / "3d").mkdir(parents=True)
        with (inputs / "3d/input.glb").open("wb") as target:
            shutil.copyfileobj(mesh.file, target)
        reference = inputs / (job_id + ext)
        with reference.open("wb") as target:
            shutil.copyfileobj(image.file, target)
        JOBS[job_id] = job
        ultratex.start_job(job, work, reference)
    except Exception:
        JOBS.pop(job_id, None)
        shutil.rmtree(work, ignore_errors=True)
        raise
    return {"job_id": job_id}


@app.post("/api/refine")
def refine_mesh(
    mesh: UploadFile = File(...),
    image: UploadFile | None = File(None),
    color_image: UploadFile | None = File(None),
    clay_image: UploadFile | None = File(None),
    resolution: int = Form(1536),
    stage_mode: Literal["single_stage", "cascade"] = Form("single_stage"),
    steps: int = Form(8, ge=1, le=50),
    guidance: float = Form(4.0, ge=0.0, le=20.0),
    guidance_mode: Literal["cfg", "apg", "fdg"] = Form("cfg"),
    accel_mode: Literal["lossless", "fast", "fastest", "off"] = Form("lossless"),
    max_tokens: int = Form(150000, ge=10000, le=300000),
    target_faces: int = Form(500000, ge=0, le=2000000),
    seed: int | None = Form(None),
    sharp_edges: bool = Form(False),
    clean_coarse: bool = Form(False),
    smooth_normals: bool = Form(True),
    remove_bg: bool = Form(True),
    project_id: str | None = Form(None),
):
    outputs_dir, uploads_dir, resolved_project = _resolve_storage_dirs(project_id)
    g = gpu_mod.gpu_info()
    plan = engine_plans(g)["direct3d_v3"]
    if not plan["enabled"]:
        raise HTTPException(503, plan["reason"])
    if resolution not in (512, 1024, 1536):
        raise HTTPException(422, "Direct3D-V3 resolution must be 512, 1024, or 1536.")
    d3d_status = direct3d.status()
    if not d3d_status["ready"]:
        raise HTTPException(503, "Direct3D-V3 runtime or weights are not ready.")
    needed_stages = [r for r in (512, 1024, 1536) if r <= resolution] if stage_mode == "cascade" else [resolution]
    missing_stages = [s for s in needed_stages if s not in d3d_status.get("available_stages", [])]
    if missing_stages:
        raise HTTPException(503, f"Missing Direct3D-V3 stage weights: {missing_stages}")

    mesh_ext = Path(mesh.filename or "coarse.glb").suffix.lower()
    if mesh_ext not in ALLOWED_REFINE_MESH_EXTS:
        raise HTTPException(422, f"Unsupported coarse mesh format: {mesh_ext}. Use GLB, OBJ, or PLY.")

    effective_color = color_image or image
    if effective_color is None and clay_image is None:
        raise HTTPException(422, "Provide a Color image, a Grey Clay image, or both.")

    if seed is None:
        seed = random.randint(0, 2_147_483_647)

    job_id = uuid.uuid4().hex[:12]
    outputs_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    refine_inputs = uploads_dir / "refine_inputs"
    refine_inputs.mkdir(parents=True, exist_ok=True)

    coarse_name = Path(mesh.filename or "coarse.glb").name
    coarse_path = refine_inputs / f"{job_id}_coarse{mesh_ext}"
    with coarse_path.open("wb") as handle:
        shutil.copyfileobj(mesh.file, handle)

    def _safe_img_ext(upload: UploadFile) -> str:
        ext = Path(upload.filename or "image.png").suffix.lower() or ".png"
        return ext if ext in ALLOWED_IMAGE_EXTS else ".png"

    color_path: Path | None = None
    if effective_color is not None:
        color_path = uploads_dir / f"{job_id}{_safe_img_ext(effective_color)}"
        with color_path.open("wb") as handle:
            shutil.copyfileobj(effective_color.file, handle)

    clay_path: Path | None = None
    if clay_image is not None:
        clay_ext = _safe_img_ext(clay_image)
        if color_path is None:
            # No color image supplied: store clay preview as the job's input thumbnail as well.
            clay_path = uploads_dir / f"{job_id}{clay_ext}"
        else:
            clay_path = refine_inputs / f"{job_id}_clay{clay_ext}"
        with clay_path.open("wb") as handle:
            shutil.copyfileobj(clay_image.file, handle)

    refinement_image_path = clay_path if clay_path is not None else color_path
    assert refinement_image_path is not None

    params = {
        "engine": "direct3d_v3",
        "resolution": resolution,
        "stage_mode": stage_mode,
        "steps": steps,
        "guidance": guidance,
        "guidance_mode": guidance_mode,
        "accel_mode": accel_mode,
        "max_tokens": max_tokens,
        "target_faces": target_faces,
        "seed": seed,
        "sharp_edges": sharp_edges,
        "clean_coarse": clean_coarse,
        "smooth_normals": smooth_normals,
        "remove_bg": remove_bg,
        "coarse_name": coarse_name,
        "has_color_image": effective_color is not None,
        "has_clay_image": clay_image is not None,
        "refinement_image_source": "clay" if clay_image is not None else "color",
    }
    extra_params = {
        "_output_dir": str(outputs_dir),
        "_uploads_dir": str(uploads_dir),
        "coarse_mesh_path": str(coarse_path),
        "image_path": str(refinement_image_path),
        "color_image_path": str(color_path) if color_path is not None else None,
        "clay_image_path": str(clay_path) if clay_path is not None else None,
    }
    if resolved_project:
        extra_params["_project_id"] = resolved_project
        _touch_project(resolved_project)
    job = pipeline_mod.Job(job_id=job_id, params={**params, **extra_params})
    JOBS[job_id] = job
    direct3d.start_job(job)
    return {"job_id": job_id, "params": params}


def _image_settings(prompt: str, seed: int | None, magic_prompt: bool) -> dict:
    prompt = prompt.strip()
    if not prompt:
        raise HTTPException(422, "Enter an image prompt.")
    if len(prompt) > 16000:
        raise HTTPException(422, "Image prompts must be at most 16,000 characters.")
    engine = ideogram.status()
    if not engine["ready"]:
        raise HTTPException(503, engine["error"])
    if magic_prompt and not engine["magic_prompt"]:
        raise HTTPException(503, "The Ideogram Magic Prompt LoRA is missing.")
    return {
        "engine": "ideogram", "prompt": prompt, "steps": 12,
        "seed": seed if seed is not None else random.randrange(2**32),
        "magic_prompt": magic_prompt,
    }


@app.post("/api/images/generate")
def generate_image(
    prompt: str = Form(...),
    width: int = Form(512),
    height: int = Form(512),
    seed: int | None = Form(None, ge=0, le=2**32 - 1),
    magic_prompt: bool = Form(False),
    project_id: str | None = Form(None),
):
    outputs_dir, _, resolved_project = _resolve_storage_dirs(project_id)
    if (width, height) not in {(512, 512), (640, 384), (384, 640)}:
        raise HTTPException(422, "Choose a supported Image Gen canvas size.")
    params = {**_image_settings(prompt, seed, magic_prompt), "width": width, "height": height,
              "_save_asset": True, "_output_dir": str(outputs_dir)}
    if resolved_project:
        params["_project_id"] = resolved_project
        _touch_project(resolved_project)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    job = JOBS[job_id] = pipeline_mod.Job(job_id=job_id, params=params)
    ideogram.start_job(job, outputs_dir / f"{job_id}.png")
    return {"job_id": job_id}


def _prepare_grey_clay_job(
    image: UploadFile,
    prompt: str,
    magic_prompt: bool,
    temp_dir: Path,
    *,
    save_dir: Path | None = None,
    project_id: str | None = None,
) -> tuple[str, pipeline_mod.Job, Path]:
    params = _image_settings(prompt, None, magic_prompt)
    ext = Path(image.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(422, "Choose a PNG, JPEG, or WebP color image.")
    if image.size is not None and image.size > 32 * 1024 * 1024:
        raise HTTPException(413, "The color image must be at most 32 MB.")
    job_id = uuid.uuid4().hex[:12]
    reference = temp_dir / f"reference{ext}"
    with reference.open("wb") as target:
        shutil.copyfileobj(image.file, target)
    params.update(width=512, height=512, max_side=768, _image_path=str(reference))
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        params["kind"] = "grey_clay"
        params["_save_asset"] = True
        params["_output_dir"] = str(save_dir)
        if project_id:
            params["_project_id"] = project_id
            _touch_project(project_id)
        output = save_dir / f"{job_id}.png"
    else:
        output = temp_dir / "grey_clay.png"
    job = JOBS[job_id] = pipeline_mod.Job(job_id=job_id, params=params)
    return job_id, job, output


@app.post("/api/refine/generate-clay")
def generate_grey_clay_image(
    image: UploadFile = File(...),
    prompt: str = Form(direct3d.GREY_CLAY_PROMPT),
    magic_prompt: bool = Form(False),
    project_id: str | None = Form(None),
):
    outputs_dir, _, resolved_project = _resolve_storage_dirs(project_id)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    save_dir = outputs_dir if resolved_project else None
    with tempfile.TemporaryDirectory(prefix="grey-clay-", dir=outputs_dir) as temp:
        job_id, job, output = _prepare_grey_clay_job(
            image, prompt, magic_prompt, Path(temp),
            save_dir=save_dir, project_id=resolved_project,
        )
        try:
            ideogram.run(job, output)
            if job.status != "done":
                raise HTTPException(500, job.error or "Grey Clay generation was cancelled.")
            return Response(output.read_bytes(), media_type="image/png")
        finally:
            JOBS.pop(job_id, None)


@app.post("/api/refine/generate-clay/start")
def start_grey_clay_image(
    image: UploadFile = File(...),
    prompt: str = Form(direct3d.GREY_CLAY_PROMPT),
    magic_prompt: bool = Form(False),
    project_id: str | None = Form(None),
):
    outputs_dir, _, resolved_project = _resolve_storage_dirs(project_id)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    save_dir = outputs_dir if resolved_project else None
    temp_dir = Path(tempfile.mkdtemp(prefix="grey-clay-", dir=outputs_dir))
    try:
        job_id, job, output = _prepare_grey_clay_job(
            image, prompt, magic_prompt, temp_dir,
            save_dir=save_dir, project_id=resolved_project,
        )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    job.params["_cleanup_dir"] = str(temp_dir)
    ideogram.start_job(job, output)
    return {"job_id": job_id}


@app.get("/api/refine/generate-clay/{job_id}/result")
def grey_clay_result(job_id: str):
    job = JOBS.get(job_id)
    if job is None or job.params.get("engine") != "ideogram" or not job.params.get("_cleanup_dir"):
        raise HTTPException(404, "Unknown Grey Clay job")
    if job.status != "done" or not job.output_path or not job.output_path.is_file():
        raise HTTPException(409, f"Grey Clay job is not finished (status={job.status})")
    data = job.output_path.read_bytes()
    shutil.rmtree(job.params["_cleanup_dir"], ignore_errors=True)
    JOBS.pop(job_id, None)
    return Response(data, media_type="image/png")


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    return job.snapshot()


@app.delete("/api/jobs/{job_id}")
def job_cancel(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    if job.params.get("engine") == "ideogram":
        ideogram.cancel_job(job)
    else:
        pipeline_mod.cancel_job(job)
    return {"ok": True}


@app.get("/api/results/{job_id}.ply")
def result(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    if job.status != "done" or not job.output_path:
        raise HTTPException(409, f"Job not finished (status={job.status})")
    if job.output_path.suffix != ".ply":
        raise HTTPException(404, "This job produces a GLB mesh, not Gaussian splats")
    return FileResponse(job.output_path, media_type="application/octet-stream",
                        filename=f"budget3d_{job_id}.ply")


class ExportRequest(BaseModel):
    job_id: str
    format: Literal["glb", "obj"] = "glb"
    quality: Literal["draft", "standard", "high"] = "standard"
    texture_size: Literal[1024, 2048, 4096] = 2048
    target_faces: int = Field(default=50000, ge=1000, le=200000)


@app.post("/api/exports")
def start_export(request: ExportRequest):
    job = JOBS.get(request.job_id)
    if not job:
        raise HTTPException(404, "Unknown generation job")
    if job.status != "done" or not job.output_path:
        raise HTTPException(409, "Generation is not finished")
    if job.params.get("engine") in GLB_ENGINES:
        raise HTTPException(400, "This engine already produces a GLB mesh. Download it from the preview.")
    export_root = None
    proj_id = job.params.get("_project_id")
    if proj_id:
        proj_out, _, _ = _resolve_storage_dirs(proj_id)
        export_root = proj_out / "exports"
    try:
        export = EXPORTS.start(job.output_path, request.model_dump(exclude={"job_id"}), root=export_root)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc))
    return export.snapshot()


def get_export(export_id):
    job = EXPORTS.jobs.get(export_id)
    if not job:
        raise HTTPException(404, "Unknown export")
    return job


@app.get("/api/exports/{export_id}")
def export_status(export_id: str):
    return get_export(export_id).snapshot()


@app.delete("/api/exports/{export_id}")
def cancel_export(export_id: str):
    job = get_export(export_id)
    EXPORTS.cancel(job)
    return job.snapshot()


@app.get("/api/exports/{export_id}/download")
def download_export(export_id: str):
    job = get_export(export_id)
    if job.status != "done" or not job.destination.exists():
        raise HTTPException(409, "Export is not ready")
    suffix = "glb" if job.settings["format"] == "glb" else "obj.zip"
    return FileResponse(job.destination, media_type="application/octet-stream",
                        filename=f"budget3d_{export_id[:12]}.{suffix}")


@app.get("/api/results/{job_id}.{ext}")
def result_mesh(job_id: str, ext: str):
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(404, "Unknown job")
    if job.params.get("engine") in GLB_ENGINES and ext.lower() == "glb":
        if job.status != "done" or not job.output_path:
            raise HTTPException(409, "Generation is not finished")
        eng = job.params.get("engine", "trellis2")
        return FileResponse(job.output_path, media_type="model/gltf-binary",
                            filename=f"{eng}_{job_id}.glb")
    # Old links cannot return a vertex-colored Poisson artifact after the rewrite.
    if ext.lower() not in ("glb", "obj"):
        raise HTTPException(404, "Unknown format")
    raise HTTPException(410, "Use the Mesh Export panel to build a textured GLB or OBJ package.")


def _register_ply_job(job_id: str, path: Path, restored: bool = True, project_id: str | None = None) -> None:
    if job_id in JOBS:
        return
    params = {"restored": restored, "engine": "budget3d", "_output_dir": str(path.parent)}
    if project_id:
        params["_project_id"] = project_id
    job = pipeline_mod.Job(job_id=job_id, params=params)
    job.status = "done"
    job.progress = 1.0
    job.output_path = path
    JOBS[job_id] = job


def _is_job_input_upload(stem: str, output_model_stems: set[str]) -> bool:
    if stem in output_model_stems:
        return True
    for suffix in ("_front", "_left", "_back", "_right", "_clay"):
        if stem.endswith(suffix) and stem[: -len(suffix)] in output_model_stems:
            return True
    return False


def _list_assets_in(
    outputs_dir: Path,
    uploads_dir: Path,
    project_id: str | None = None,
    *,
    register_jobs: bool = True,
) -> list[dict]:
    assets = []
    output_model_stems: set[str] = set()
    if outputs_dir.is_dir():
        for path in outputs_dir.iterdir():
            if path.is_file() and path.suffix.lower() in ALLOWED_MODEL_EXTS:
                output_model_stems.add(path.stem)
        for path in outputs_dir.iterdir():
            if not path.is_file():
                continue
            ext = path.suffix.lower()
            if ext not in (ALLOWED_MODEL_EXTS | ALLOWED_IMAGE_EXTS):
                continue
            if ext in ALLOWED_IMAGE_EXTS:
                if path.name.endswith("_preview.png"):
                    continue
                if path.name.endswith("_input.png") and path.stem[: -len("_input")] in output_model_stems:
                    continue
            if register_jobs and ext == ".ply":
                _register_ply_job(path.stem, path, project_id=project_id)
            entry = _build_asset_entry("outputs", path, outputs_dir, uploads_dir, project_id)
            if entry:
                assets.append(entry)
    if uploads_dir.is_dir():
        for path in uploads_dir.iterdir():
            if not path.is_file():
                continue
            ext = path.suffix.lower()
            if ext not in (ALLOWED_IMAGE_EXTS | ALLOWED_MODEL_EXTS):
                continue
            if ext in ALLOWED_IMAGE_EXTS:
                if path.name.endswith("_preview.png"):
                    continue
                if _is_job_input_upload(path.stem, output_model_stems):
                    continue
            if register_jobs and ext == ".ply":
                _register_ply_job(f"upload_{path.stem}", path, project_id=project_id)
            entry = _build_asset_entry("uploads", path, outputs_dir, uploads_dir, project_id)
            if entry:
                assets.append(entry)
    assets.sort(key=lambda item: item["created_at"], reverse=True)
    return assets


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class ProjectUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


@app.get("/api/projects")
def list_projects():
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    projects = []
    for proj_dir in PROJECTS_DIR.iterdir():
        if proj_dir.is_dir() and PROJECT_ID_RE.match(proj_dir.name):
            entry = _read_project_entry(proj_dir)
            if entry:
                projects.append(entry)
    projects.sort(key=lambda item: (item["updated_at"], item["created_at"]), reverse=True)
    return {"projects": projects}


@app.post("/api/projects")
def create_project(req: ProjectCreateRequest):
    name = req.name.strip()
    if not name:
        raise HTTPException(422, "Enter a project name.")
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    base_slug = _slugify_project_name(name)
    project_id = base_slug
    if (PROJECTS_DIR / project_id).exists():
        project_id = f"{base_slug}-{uuid.uuid4().hex[:6]}"
    proj_dir = _project_dir(project_id, must_exist=False)
    (proj_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (proj_dir / "uploads").mkdir(parents=True, exist_ok=True)
    now = time.time()
    meta = {
        "id": project_id,
        "name": name,
        "created_at": now,
        "updated_at": now,
    }
    (proj_dir / PROJECT_META_FILE).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"project": _read_project_entry(proj_dir)}


@app.patch("/api/projects/{project_id}")
def rename_project(project_id: str, req: ProjectUpdateRequest):
    name = req.name.strip()
    if not name:
        raise HTTPException(422, "Enter a project name.")
    proj_dir = _project_dir(project_id, must_exist=True)
    meta_path = proj_dir / PROJECT_META_FILE
    meta = {}
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                meta = loaded
        except (ValueError, OSError):
            meta = {}
    meta["id"] = proj_dir.name
    meta["name"] = name
    meta.setdefault("created_at", proj_dir.stat().st_ctime)
    meta["updated_at"] = time.time()
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"project": _read_project_entry(proj_dir)}


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str):
    proj_dir = _project_dir(project_id, must_exist=True)
    active = [
        j for j in JOBS.values()
        if j.params.get("_project_id") == proj_dir.name
        and j.status not in ("done", "error", "cancelled")
    ]
    if active:
        raise HTTPException(409, "Wait for active jobs in this project to finish before deleting.")
    for job_id in [k for k, j in JOBS.items() if j.params.get("_project_id") == proj_dir.name]:
        JOBS.pop(job_id, None)
    shutil.rmtree(proj_dir)
    return {"ok": True}


@app.get("/api/assets")
def list_assets(project_id: str | None = None):
    outputs_dir, uploads_dir, resolved_project = _resolve_storage_dirs(project_id)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    return {"assets": _list_assets_in(outputs_dir, uploads_dir, project_id=resolved_project)}


@app.get("/api/projects/{project_id}/assets/file/{scope}/{filename}")
def get_project_asset_file(project_id: str, scope: str, filename: str):
    target = _safe_asset_path(scope, filename, project_id=project_id)
    if not target.is_file():
        raise HTTPException(404, "Asset not found")
    media_type = ASSET_MEDIA_TYPES.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(target, media_type=media_type, filename=target.name)


@app.get("/api/assets/file/{scope}/{filename}")
def get_asset_file(scope: str, filename: str, project_id: str | None = None):
    target = _safe_asset_path(scope, filename, project_id=project_id)
    if not target.is_file():
        raise HTTPException(404, "Asset not found")
    media_type = ASSET_MEDIA_TYPES.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(target, media_type=media_type, filename=target.name)


@app.post("/api/assets/upload")
def upload_asset(file: UploadFile = File(...), project_id: str | None = Form(None)):
    outputs_dir, uploads_dir, resolved_project = _resolve_storage_dirs(project_id)
    orig_name = Path(file.filename or "asset.png").name
    ext = Path(orig_name).suffix.lower()
    if ext not in (ALLOWED_IMAGE_EXTS | ALLOWED_MODEL_EXTS):
        raise HTTPException(422, f"Unsupported asset format: {ext}")
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(orig_name).stem).strip("._") or "asset"
    dest_name = f"{stem[:40]}_{uuid.uuid4().hex[:6]}{ext}"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    dest = uploads_dir / dest_name
    with dest.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)
    if ext == ".ply":
        _register_ply_job(f"upload_{dest.stem}", dest, restored=False, project_id=resolved_project)
    _touch_project(resolved_project)
    entry = _build_asset_entry("uploads", dest, outputs_dir, uploads_dir, resolved_project)
    return {"asset": entry}


def _save_asset_thumbnail(
    scope: str,
    filename: str,
    file: UploadFile,
    project_id: str | None = None,
) -> dict:
    target = _safe_asset_path(scope, filename, project_id=project_id)
    if not target.is_file() or target.suffix.lower() not in ALLOWED_MODEL_EXTS:
        raise HTTPException(404, "3D asset not found")
    data = file.file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "Thumbnail image is too large")
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(422, "Thumbnail must be a valid PNG image")
    preview = target.with_name(f"{target.stem}_preview.png")
    tmp = preview.with_suffix(".png.tmp")
    tmp.write_bytes(data)
    tmp.replace(preview)
    return {"preview_url": _asset_file_url(scope, preview.name, project_id)}


@app.post("/api/projects/{project_id}/assets/{scope}/{filename}/thumbnail")
def upload_project_asset_thumbnail(
    project_id: str,
    scope: str,
    filename: str,
    file: UploadFile = File(...),
):
    return _save_asset_thumbnail(scope, filename, file, project_id=project_id)


@app.post("/api/assets/{scope}/{filename}/thumbnail")
def upload_asset_thumbnail(
    scope: str,
    filename: str,
    file: UploadFile = File(...),
    project_id: str | None = None,
):
    return _save_asset_thumbnail(scope, filename, file, project_id=project_id)


def _delete_asset_file(scope: str, filename: str, project_id: str | None = None) -> dict:
    target = _safe_asset_path(scope, filename, project_id=project_id)
    if not target.is_file():
        raise HTTPException(404, "Asset not found")
    stem = target.stem
    ext = target.suffix.lower()
    target.unlink()
    if ext in ALLOWED_MODEL_EXTS:
        preview = target.with_name(f"{stem}_preview.png")
        preview.unlink(missing_ok=True)
    if scope == "outputs":
        for sibling_ext in (".json", ".log"):
            sibling = target.with_suffix(sibling_ext)
            if sibling.is_file():
                sibling.unlink()
        JOBS.pop(stem, None)
    else:
        JOBS.pop(f"upload_{stem}", None)
    _touch_project(project_id)
    return {"ok": True}


@app.delete("/api/projects/{project_id}/assets/{scope}/{filename}")
def delete_project_asset(project_id: str, scope: str, filename: str):
    return _delete_asset_file(scope, filename, project_id=project_id)


@app.delete("/api/assets/{scope}/{filename}")
def delete_asset(scope: str, filename: str, project_id: str | None = None):
    return _delete_asset_file(scope, filename, project_id=project_id)


@app.get("/api/models")
def list_models():
    return {"models": model_manager.list_models()}


@app.post("/api/models/{model_id}/install")
def install_model(model_id: str, repair: bool = False):
    if repair and any(job.status not in ("done", "error", "cancelled") for job in JOBS.values()):
        raise HTTPException(409, "Wait for generation to finish before repair.")
    try:
        task = model_manager.start_install(model_id, repair=repair)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    return {"ok": True, "task": task.snapshot()}


@app.post("/api/models/{model_id}/pause")
def pause_model_install(model_id: str):
    try:
        return model_manager.pause_install(model_id).snapshot()
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))


@app.post("/api/models/{model_id}/cancel")
def cancel_model_install(model_id: str):
    task = model_manager.cancel_install(model_id)
    if task is None:
        raise HTTPException(404, "No active installation for model")
    return {"ok": True, "task": task.snapshot()}


@app.delete("/api/models/{model_id}")
def uninstall_model(model_id: str):
    active_jobs = [
        j for j in JOBS.values()
        if j.status in ("queued", "preprocessing", "sampling", "decoding", "texturing", "exporting")
    ]
    if active_jobs:
        raise HTTPException(409, "Cannot uninstall models while a generation job is running.")
    try:
        return model_manager.uninstall_model(model_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("BUDGET3D_PORT", "8642")))
