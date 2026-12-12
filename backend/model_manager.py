"""Manage local AI model weights: status inspection, download/install, and uninstall."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import struct
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import storage_paths as storage
from typing import Callable

import direct3d
import pipeline as pipeline_mod
import trellis

HF_PIXAL3D = "https://huggingface.co/Comfy-Org/Pixal3D/resolve/main"
HF_TRELLIS2 = "https://huggingface.co/microsoft/TRELLIS.2-4B/resolve/main/ckpts"
HF_TRELLIS1 = "https://huggingface.co/microsoft/TRELLIS-image-large/resolve/main/ckpts"
HF_BUDGET3D_IDOL = "https://huggingface.co/BudgetAny/Budget3D-Idol/resolve/main"
HF_BUDGET3D_TURBO = "https://huggingface.co/BudgetAny/Budget3D-Idol-Turbo/resolve/main"
HF_DIRECT3D_INT8 = "https://huggingface.co/MostAadTech/Direct3D-V3-INT8/resolve/main"


@dataclass
class InstallTask:
    model_id: str
    status: str = "idle"  # idle | downloading | installing | done | error | cancelled
    progress: float = 0.0
    message: str = ""
    error: str | None = None
    _cancel: threading.Event = field(default_factory=threading.Event, repr=False)

    def snapshot(self) -> dict:
        return {
            "model_id": self.model_id,
            "status": self.status,
            "progress": round(self.progress, 4),
            "message": self.message,
            "error": self.error,
        }


TASKS: dict[str, InstallTask] = {}
TASKS_LOCK = threading.Lock()


def _model_specs() -> list[dict]:
    w_dir = pipeline_mod.WEIGHTS_DIR
    m_dir = trellis.MODELS
    d3d_dir = direct3d.find_models_dir()
    def resource(repo, name, directory):
        return {"label": name, "path": directory / name,
                "url": f"https://huggingface.co/{repo}/resolve/main/{name}"}

    dino = w_dir / "dinov3/vith16plus_lvd1689m"
    return [
        {
            "id": "budget3d_shared",
            "category": "3DGS Model",
            "name": "Idol shared models",
            "description": "DINOv3, FLUX.2 VAE, BiRefNet and Idol network weights for both presets.",
            "files": [
                *[resource("speridlabs/idol", name, w_dir / "idol") for name in
                  ("config.json", "birefnet.safetensors", "decoder.safetensors",
                   "decoder_gs.safetensors", "denoiser.safetensors")],
                *[resource("black-forest-labs/FLUX.2-klein-4B", name, w_dir / "flux") for name in
                  ("vae/config.json", "vae/diffusion_pytorch_model.safetensors")],
                *[{"label": "DINOv3 " + name, "path": dino / name, "convert": True}
                  for name in ("config.json", "preprocessor_config.json", "model.safetensors")],
            ],
        },
        {
            "id": "budget3d_idol",
            "requires": ["budget3d_shared"],
            "name": "Budget3D Idol",
            "category": "3DGS Model",
            "description": "High & Medium quality 3D Gaussian Splat model (~1.5 GB).",
            "files": [
                {
                    "label": "budget3d_idol.safetensors",
                    "path": w_dir / "budget3d_idol.safetensors",
                    "url": f"{HF_BUDGET3D_IDOL}/budget3d_idol.safetensors",
                },
            ],
            "aux_files": [
                {
                    "label": "config.json",
                    "path": w_dir / "config.json",
                    "url": f"{HF_BUDGET3D_IDOL}/config.json",
                },
            ],
        },
        {
            "id": "budget3d_turbo",
            "requires": ["budget3d_shared"],
            "name": "Budget3D Idol-Turbo",
            "category": "3DGS Model",
            "description": "Fast 5-step Gaussian Splat model for Low / Custom presets (~1.5 GB).",
            "files": [
                {
                    "label": "idol_turbo_lora.safetensors",
                    "path": w_dir / "idol_turbo_lora.safetensors",
                    "url": "https://huggingface.co/speridlabs/idol-turbo/resolve/main/idol_turbo_lora.safetensors",
                },
                {
                    "label": "budget3d_idol_turbo.safetensors",
                    "path": w_dir / "budget3d_idol_turbo.safetensors",
                    "url": f"{HF_BUDGET3D_TURBO}/budget3d_idol_turbo.safetensors",
                },
            ],
        },
        {
            "id": "trellis2",
            "name": "TRELLIS.2 (BF16)",
            "category": "Mesh Model",
            "description": "Single-view textured mesh generation (shape + 512/1024 texture DiT).",
            "requires": ["mesh_common"],
            "files": [
                {
                    "label": "budget3d_trellis_shape_bf16.safetensors",
                    "path": m_dir / "diffusion_models/budget3d_trellis_shape_bf16.safetensors",
                    "repack": {
                        "sources": [
                            ("ss_flow_img_dit_1_3B_64_bf16.safetensors", "structure_model."),
                            ("slat_flow_img2shape_dit_1_3B_512_bf16.safetensors", "img2shape_512."),
                            ("slat_flow_img2shape_dit_1_3B_1024_bf16.safetensors", "img2shape."),
                        ],
                    },
                },
                {
                    "label": "budget3d_trellis_texture_512_bf16.safetensors",
                    "path": m_dir / "diffusion_models/budget3d_trellis_texture_512_bf16.safetensors",
                    "repack": {
                        "sources": [("slat_flow_imgshape2tex_dit_1_3B_512_bf16.safetensors", "shape2txt.")],
                        "metadata": {"is_512": "true"},
                    },
                },
                {
                    "label": "budget3d_trellis_texture_1024_bf16.safetensors",
                    "path": m_dir / "diffusion_models/budget3d_trellis_texture_1024_bf16.safetensors",
                    "repack": {
                        "sources": [("slat_flow_imgshape2tex_dit_1_3B_1024_bf16.safetensors", "shape2txt.")],
                    },
                },
            ],
        },
        {
            "id": "pixal3d",
            "name": "Pixal3D (INT8 ConvRot)",
            "category": "Mesh Model",
            "description": "Single-view INT8 quantized Pixal3D mesh model (~5.6 GB).",
            "requires": ["mesh_common"],
            "files": [
                {
                    "label": "pixal3d_int8_convrot.safetensors",
                    "path": m_dir / "diffusion_models/pixal3d_int8_convrot.safetensors",
                    "url": f"{HF_PIXAL3D}/diffusion_models/pixal3d_int8_convrot.safetensors",
                },
            ],
        },
        {
            "id": "pixal3d_multiview",
            "name": "Pixal3D Multi-View (INT8)",
            "category": "Mesh Model",
            "description": "4-View (Front/Left/Back/Right) INT8 quantized mesh model (~5.6 GB).",
            "requires": ["mesh_common"],
            "files": [
                {
                    "label": "pixal3d_multiview_int8_convrot.safetensors",
                    "path": m_dir / "diffusion_models/pixal3d_multiview_int8_convrot.safetensors",
                    "url": f"{HF_PIXAL3D}/diffusion_models/pixal3d_multiview_int8_convrot.safetensors",
                },
            ],
        },
        {
            "id": "birefnet",
            "name": "BiRefNet Background Removal",
            "category": "Preprocessing",
            "description": "Automatic background removal for Mesh Model photo inputs (~444 MB).",
            "files": [
                {
                    "label": "birefnet.safetensors",
                    "path": m_dir / "background_removal/birefnet.safetensors",
                    "url": f"{HF_PIXAL3D}/background_removal/birefnet.safetensors",
                },
            ],
        },
        {
            "id": "mesh_common",
            "name": "Mesh Shared Base (DINOv3 + VAEs)",
            "category": "Shared Base",
            "description": "Shared encoder & shape/texture VAEs used by TRELLIS.2 and Pixal3D.",
            "files": [
                {
                    "label": "dino_v3_L_naf_fp32.safetensors",
                    "path": m_dir / "clip_vision/dino_v3_L_naf_fp32.safetensors",
                    "url": f"{HF_PIXAL3D}/clip_vision/dino_v3_L_naf_fp32.safetensors",
                },
                {
                    "label": "budget3d_trellis_shape_vae.safetensors",
                    "path": m_dir / "vae/budget3d_trellis_shape_vae.safetensors",
                    "repack": {
                        "sources": [
                            ("ss_dec_conv3d_16l8_fp16.safetensors", "struct_dec.", "trellis1"),
                            ("shape_dec_next_dc_f16c32_fp16.safetensors", "shape_dec."),
                        ],
                    },
                },
                {
                    "label": "budget3d_trellis_texture_vae.safetensors",
                    "path": m_dir / "vae/budget3d_trellis_texture_vae.safetensors",
                    "repack": {
                        "sources": [("tex_dec_next_dc_f16c32_fp16.safetensors", "txt_dec.")],
                    },
                },
            ],
        },
        {
            "id": "direct3d_v3",
            "name": "Direct3D-V3 (INT8 Refiner)",
            "category": "3D Mesh Refine",
            "description": "High-detail 512/1024/1536 mesh geometry refiner (DINOv3 ViT-H+ & INT8 stages, ~7.2 GB).",
            "files": [
                {
                    "label": "image_encoder/model.safetensors",
                    "path": d3d_dir / "image_encoder/model.safetensors",
                    "url": f"{HF_DIRECT3D_INT8}/image_encoder/model.safetensors",
                },
                {
                    "label": "shape_transformers_512/model.safetensors",
                    "path": d3d_dir / "shape_transformers_512/model.safetensors",
                    "url": f"{HF_DIRECT3D_INT8}/shape_transformers_512/model.safetensors",
                },
                {
                    "label": "shape_transformers_1024/model.safetensors",
                    "path": d3d_dir / "shape_transformers_1024/model.safetensors",
                    "url": f"{HF_DIRECT3D_INT8}/shape_transformers_1024/model.safetensors",
                },
                {
                    "label": "shape_transformers_1536/model.safetensors",
                    "path": d3d_dir / "shape_transformers_1536/model.safetensors",
                    "url": f"{HF_DIRECT3D_INT8}/shape_transformers_1536/model.safetensors",
                },
            ],
            "aux_files": [
                {
                    "label": "model_index.json",
                    "path": d3d_dir / "model_index.json",
                    "url": f"{HF_DIRECT3D_INT8}/model_index.json",
                },
                {
                    "label": "config.json",
                    "path": d3d_dir / "config.json",
                    "url": f"{HF_DIRECT3D_INT8}/config.json",
                },
                {
                    "label": "image_encoder/config.json",
                    "path": d3d_dir / "image_encoder/config.json",
                    "url": f"{HF_DIRECT3D_INT8}/image_encoder/config.json",
                },
                {
                    "label": "image_encoder/preprocessor_config.json",
                    "path": d3d_dir / "image_encoder/preprocessor_config.json",
                    "url": f"{HF_DIRECT3D_INT8}/image_encoder/preprocessor_config.json",
                },
                {
                    "label": "shape_transformers_512/config.json",
                    "path": d3d_dir / "shape_transformers_512/config.json",
                    "url": f"{HF_DIRECT3D_INT8}/shape_transformers_512/config.json",
                },
                {
                    "label": "shape_transformers_1024/config.json",
                    "path": d3d_dir / "shape_transformers_1024/config.json",
                    "url": f"{HF_DIRECT3D_INT8}/shape_transformers_1024/config.json",
                },
                {
                    "label": "shape_transformers_1536/config.json",
                    "path": d3d_dir / "shape_transformers_1536/config.json",
                    "url": f"{HF_DIRECT3D_INT8}/shape_transformers_1536/config.json",
                },
            ],
        },
    ]


def _find_spec(model_id: str) -> dict | None:
    for spec in _model_specs():
        if spec["id"] == model_id:
            return spec
    return None


def list_models() -> list[dict]:
    specs = _model_specs()
    out = []
    for spec in specs:
        file_infos = []
        total_size = 0
        installed_count = 0
        for item in spec["files"]:
            p: Path = item["path"]
            exists = p.is_file()
            size = p.stat().st_size if exists else 0
            if exists:
                installed_count += 1
                total_size += size
            file_infos.append({
                "label": item["label"],
                "exists": exists,
                "size_bytes": size,
            })
        total_files = len(spec["files"])
        deps_ready = all(item["path"].is_file() for dep in spec.get("requires", [])
                         for item in _find_spec(dep)["files"])
        installed = installed_count == total_files and deps_ready
        partial = installed_count > 0 and not installed
        with TASKS_LOCK:
            task = TASKS.get(spec["id"])
            task_snap = task.snapshot() if task else None
        out.append({
            "id": spec["id"],
            "name": spec["name"],
            "category": spec["category"],
            "description": spec["description"],
            "requires": spec.get("requires", []),
            "installed": installed,
            "partially_installed": partial,
            "size_bytes": total_size,
            "files": file_infos,
            "task": task_snap,
        })
    return out


def _download_file(
    url: str,
    dest: Path,
    cancel_event: threading.Event,
    on_progress: Callable[[int, int | None], None],
) -> None:
    if dest.is_file():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".download")
    req = urllib.request.Request(url, headers={"User-Agent": "Budget3D-Studio/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            length_hdr = resp.headers.get("Content-Length")
            total = int(length_hdr) if length_hdr and length_hdr.isdigit() else None
            done = 0
            chunk_size = 1024 * 1024
            with tmp.open("wb") as out:
                while True:
                    if cancel_event.is_set():
                        raise RuntimeError("Cancelled")
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    on_progress(done, total)
        if not done or (total and done != total):
            raise RuntimeError("Incomplete download")
        tmp.replace(dest)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise


def _ensure_repack_source(
    filename: str,
    origin: str,
    cancel_event: threading.Event,
    on_progress: Callable[[int, int | None], None],
) -> Path:
    if origin == "trellis1":
        local = storage.storage_path(".runtime-cache/trellis", trellis.ROOT / ".runtime-cache/trellis") / filename
        url = f"{HF_TRELLIS1}/{filename}"
    else:
        local = trellis.ROOT / "TRELLIS.2/ckpts" / filename
        url = f"{HF_TRELLIS2}/{filename}"
    if not local.is_file():
        _download_file(url, local, cancel_event, on_progress)
    return local


def _repack_safetensors(
    sources: list[tuple[Path, str]],
    destination: Path,
    metadata: dict | None,
    cancel_event: threading.Event,
) -> None:
    if destination.is_file():
        return
    header = {}
    offset = 0
    inputs = []
    for path, prefix in sources:
        with path.open("rb") as source:
            size = struct.unpack("<Q", source.read(8))[0]
            original = json.loads(source.read(size))
        data_size = max(v["data_offsets"][1] for k, v in original.items() if k != "__metadata__")
        for name, value in original.items():
            if name == "__metadata__":
                continue
            entry = dict(value)
            entry["data_offsets"] = [n + offset for n in entry["data_offsets"]]
            header[prefix + name] = entry
        inputs.append((path, size + 8, data_size))
        offset += data_size
    header["__metadata__"] = {"source": "microsoft/TRELLIS.2-4B", **(metadata or {})}
    encoded = json.dumps(header, separators=(",", ":")).encode()
    encoded += b" " * (-len(encoded) % 8)
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(".partial")
    try:
        with tmp.open("wb") as target:
            target.write(struct.pack("<Q", len(encoded)))
            target.write(encoded)
            for path, start, remaining in inputs:
                with path.open("rb") as source:
                    source.seek(start)
                    while remaining:
                        if cancel_event.is_set():
                            raise RuntimeError("Cancelled")
                        chunk = source.read(min(4 * 1024 * 1024, remaining))
                        if not chunk:
                            raise ValueError(f"Truncated checkpoint: {path}")
                        target.write(chunk)
                        remaining -= len(chunk)
        tmp.replace(destination)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise


def _install_spec_files(spec: dict, task: InstallTask, step_offset: float, step_span: float) -> None:
    items = list(spec.get("aux_files", [])) + list(spec["files"])
    total_items = max(len(items), 1)
    for idx, item in enumerate(items):
        if task._cancel.is_set():
            raise RuntimeError("Cancelled")
        dest: Path = item["path"]
        base_prog = step_offset + step_span * (idx / total_items)
        item_span = step_span / total_items
        if dest.is_file():
            task.progress = base_prog + item_span
            continue

        if "url" in item:
            task.status = "downloading"
            task.message = f"Downloading {item['label']}…"

            def report(done: int, total: int | None, b=base_prog, s=item_span, lbl=item["label"]):
                if total:
                    task.progress = min(0.99, b + s * (done / total))
                    task.message = f"Downloading {lbl} ({done // 1048576}/{total // 1048576} MB)…"
                else:
                    task.message = f"Downloading {lbl} ({done // 1048576} MB)…"

            _download_file(item["url"], dest, task._cancel, report)
        elif item.get("convert"):
            task.status = "installing"
            task.message = "Downloading and converting DINOv3…"
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest.parent.parent) as tmp:
                cmd = [sys.executable, "-X", "utf8", "scripts/convert_dinov3_to_hf.py",
                       "--model-name", dest.parent.name, "--save-dir", tmp]
                env = dict(os.environ, HF_HUB_OFFLINE="0", HF_HUB_CACHE=str(Path(tmp) / "hub"))
                with subprocess.Popen(cmd, cwd=pipeline_mod.REPO_DIR, env=env) as proc:
                    while proc.poll() is None:
                        if task._cancel.wait(0.3):
                            proc.kill()
                            raise RuntimeError("Cancelled")
                    if proc.returncode:
                        raise RuntimeError("DINOv3 conversion failed. Check network and free disk space.")
                for name in ("config.json", "preprocessor_config.json", "model.safetensors"):
                    (Path(tmp) / dest.parent.name / name).replace(dest.parent / name)
        elif "repack" in item:
            task.status = "installing"
            repack_cfg = item["repack"]
            resolved_sources = []
            for src_entry in repack_cfg["sources"]:
                fname, prefix = src_entry[0], src_entry[1]
                origin = src_entry[2] if len(src_entry) > 2 else "trellis2"
                task.message = f"Preparing {fname}…"
                src_path = _ensure_repack_source(
                    fname,
                    origin,
                    task._cancel,
                    lambda d, t, lbl=fname: setattr(
                        task,
                        "message",
                        f"Downloading {lbl} ({d // 1048576}" + (f"/{t // 1048576}" if t else "") + " MB)…",
                    ),
                )
                resolved_sources.append((src_path, prefix))
            task.message = f"Installing {item['label']}…"
            _repack_safetensors(resolved_sources, dest, repack_cfg.get("metadata"), task._cancel)
        task.progress = min(0.99, base_prog + item_span)


def start_install(model_id: str) -> InstallTask:
    spec = _find_spec(model_id)
    if spec is None:
        raise KeyError(f"Unknown model: {model_id}")

    with TASKS_LOCK:
        if any(t.model_id != model_id and t.status in ("downloading", "installing") for t in TASKS.values()):
            raise RuntimeError("Wait for the current model installation to finish.")
        existing = TASKS.get(model_id)
        if existing and existing.status in ("downloading", "installing"):
            return existing
        task = InstallTask(model_id=model_id, status="downloading", progress=0.01, message="Starting…")
        TASKS[model_id] = task

    def worker():
        try:
            deps = [d for d in spec.get("requires", []) if _find_spec(d)]
            total_steps = len(deps) + 1
            for i, dep_id in enumerate(deps):
                dep_spec = _find_spec(dep_id)
                if dep_spec:
                    _install_spec_files(dep_spec, task, i / total_steps, 1 / total_steps)
            _install_spec_files(spec, task, len(deps) / total_steps, 1 / total_steps)
            task.status = "done"
            task.progress = 1.0
            task.message = "Installed"
        except Exception as exc:  # noqa: BLE001
            if task._cancel.is_set():
                task.status = "cancelled"
                task.message = "Cancelled"
            else:
                task.status = "error"
                task.error = str(exc)
                task.message = "Install failed"

    threading.Thread(target=worker, daemon=True).start()
    return task


def cancel_install(model_id: str) -> InstallTask | None:
    with TASKS_LOCK:
        task = TASKS.get(model_id)
    if task and task.status in ("downloading", "installing"):
        task._cancel.set()
    return task


def uninstall_model(model_id: str) -> dict:
    spec = _find_spec(model_id)
    if spec is None:
        raise KeyError(f"Unknown model: {model_id}")
    with TASKS_LOCK:
        task = TASKS.get(model_id)
        if any(t.status in ("downloading", "installing") for t in TASKS.values()):
            raise RuntimeError("Cannot uninstall while installation is in progress.")
        TASKS.pop(model_id, None)

    removed = []
    for item in spec["files"]:
        p: Path = item["path"]
        if p.is_file():
            p.unlink()
            removed.append(item["label"])
        for suffix in (".download", ".partial"):
            tmp = p.with_suffix(p.suffix + suffix)
            if tmp.exists():
                tmp.unlink(missing_ok=True)
    return {"ok": True, "model_id": model_id, "removed": removed}
