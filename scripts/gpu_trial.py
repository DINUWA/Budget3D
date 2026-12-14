"""Offline Windows preview GPU trial. Use the Python shipped with Studio."""
import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time


def digest(path):
    sha = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def assess(info, target):
    if not info.get("available"):
        return "runtime_unavailable"
    runtime = info.get("runtime")
    if target == "radeon" and (runtime != "ROCm" or not re.search(r"\bRadeon\b", info.get("name") or "", re.I)):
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
    report["backend_sha256"] = {
        name: digest(backend / name)
        for name in ("gpu.py", "runtime_policy.py", "pipeline.py")
        if (backend / name).is_file()
    }
    sys.path.insert(0, str(backend))
    os.environ.update(HF_HUB_OFFLINE="1", PYTHONNOUSERSITE="1", PYTHONPATH="")
    if args.target != "current":
        os.environ["BUDGET3D_PREFER_ROCM"] = "1" if args.target == "radeon" else "0"
    import gpu
    info = gpu.gpu_info()
    report["gpu"] = {key: info.get(key) for key in (
        "available", "name", "runtime", "vram_gb", "device_index", "cuda_version",
        "hip_version", "capability", "recommended_preset", "native_bf16")}
    report["adapters"] = [{k: row.get(k) for k in ("name", "vendor", "driver")}
                          for row in info.get("adapters", [])]
    report["engines"] = {key: bool(plan["enabled"]) for key, plan in info["engines"].items()}
    report["amd_preferred"] = os.environ.get("BUDGET3D_PREFER_ROCM") == "1"
    report["fallback"] = report["amd_preferred"] and info.get("runtime") == "CUDA"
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
    report["cpu_encoder"] = bool(job.params.get("cpu_encoder"))
    report["memory_retry"] = bool(job.params.get("memory_retry"))
    report["budget"] = job.params["budget"]
    if job.status != "done" or not job.output_path:
        return "generation_failed"
    try:
        report["vertices"] = inspect_ply(job.output_path)
        report["ply_sha256"] = digest(job.output_path)
    except Exception:
        return "invalid_ply"
    report["generation"] = "passed"
    return "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio", type=Path, required=True)
    parser.add_argument("--target", choices=("auto", "current", "gtx", "radeon"), required=True)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--output", type=Path)
    output.add_argument("--stdout", action="store_true", help="Probe only, print JSON")
    parser.add_argument("--models", type=Path)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    if bool(args.image) != bool(args.models):
        parser.error("Use --image and --models together")
    if args.stdout and args.image:
        parser.error("Generation needs an output folder")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    report = dict(target=args.target, generation="not_run", utc=datetime.now(timezone.utc).isoformat())
    try:
        report["status"] = run(args, report)
    except Exception as error:
        report.update(status="trial_error", error_type=type(error).__name__)
    if args.stdout:
        print(json.dumps(report))
        return 1 if report["status"] in ("missing_backend", "trial_error") else 0
    (args.output / "gpu.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(report["status"], report["generation"])
    return 0 if report["status"] in ("ready", "passed") else 1


if __name__ == "__main__":
    sys.exit(main())
