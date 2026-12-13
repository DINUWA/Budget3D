"""Offline Windows preview GPU trial. Use the Python shipped with Studio."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time


def assess(info, target):
    if not info.get("available"):
        return "runtime_unavailable"
    runtime = info.get("runtime")
    if target == "radeon" and runtime != "ROCm":
        return "expected_rocm"
    if target == "gtx" and (runtime != "CUDA" or not re.search(r"\bGTX\b", info.get("name") or "", re.I)):
        return "expected_gtx"
    if not info["engines"]["budget3d"]["enabled"]:
        return "idol_disabled"
    return "ready"


def inspect_ply(path):
    import numpy as np
    from plyfile import PlyData
    vertices = PlyData.read(path)["vertex"].data
    if not len(vertices) or not {"x", "y", "z"}.issubset(vertices.dtype.names):
        raise ValueError("Missing vertex positions")
    if not all(np.isfinite(vertices[field]).all() for field in vertices.dtype.names):
        raise ValueError("Non-finite vertex attributes")
    return len(vertices)


def run(args, report):
    backend = args.studio.resolve() / "backend"
    if not (backend / "runtime_policy.py").is_file():
        return "missing_backend"
    sys.path.insert(0, str(backend))
    os.environ.update(HF_HUB_OFFLINE="1", PYTHONNOUSERSITE="1", PYTHONPATH="",
                      BUDGET3D_PREFER_ROCM="1" if args.target == "radeon" else "0")
    import gpu
    info = gpu.gpu_info()
    report["gpu"] = {key: info.get(key) for key in (
        "available", "name", "runtime", "vram_gb", "device_index", "cuda_version",
        "hip_version", "capability", "recommended_preset", "native_bf16")}
    report["adapters"] = [{k: row.get(k) for k in ("name", "vendor", "driver")}
                          for row in info.get("adapters", [])]
    report["engines"] = {key: bool(plan["enabled"]) for key, plan in info["engines"].items()}
    status = assess(info, args.target)
    if status != "ready" or not args.image:
        return status
    if not args.image.is_file():
        return "missing_image"
    os.environ.update(BUDGET3D_DATA_DIR=str(args.output.resolve()),
                      BUDGET3D_MODELS_DIR=str(args.models.resolve()))
    import pipeline
    if not pipeline.CKPT["turbo"].is_file() or not (pipeline.WEIGHTS_DIR / "idol/config.json").is_file():
        return "missing_turbo_weights"
    plan = info["engines"]["budget3d"]
    job = pipeline.Job("trial", dict(model="turbo", budget=gpu.PRESETS["low"]["budget"],
                                    image_path=str(args.image.resolve()), seed=42, fast=False,
                                    precision=plan["precision"], sequential=plan["sequential"],
                                    cpu_encoder=plan["cpu_encoder"]))
    report["generation"] = "failed"
    start = time.monotonic()
    pipeline._run(job)
    report["seconds"] = round(time.monotonic() - start, 2)
    report["memory_retry"] = bool(job.params.get("memory_retry"))
    report["budget"] = job.params["budget"]
    if job.status != "done" or not job.output_path:
        return "generation_failed"
    try:
        report["vertices"] = inspect_ply(job.output_path)
    except Exception:
        return "invalid_ply"
    report["generation"] = "passed"
    return "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio", type=Path, required=True)
    parser.add_argument("--target", choices=("auto", "gtx", "radeon"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    if bool(args.image) != bool(args.models):
        parser.error("Use --image and --models together")
    args.output.mkdir(parents=True, exist_ok=False)
    report = dict(target=args.target, generation="not_run", utc=datetime.now(timezone.utc).isoformat())
    try:
        report["status"] = run(args, report)
    except Exception as error:
        report.update(status="trial_error", error_type=type(error).__name__)
    (args.output / "gpu.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(report["status"], report["generation"])
    return 0 if report["status"] in ("ready", "passed") else 1


if __name__ == "__main__":
    sys.exit(main())
