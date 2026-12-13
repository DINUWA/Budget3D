"""Review local gpu_trial.py reports without loading Studio or any GPU runtime."""
import argparse
import json
import math
from pathlib import Path
import re


def classify(report, target):
    if not isinstance(report, dict) or report.get("target") != target:
        return "wrong_target"
    gpu = report.get("gpu")
    engines = report.get("engines")
    if not isinstance(gpu, dict) or gpu.get("available") is not True:
        return "runtime_unavailable"
    name = gpu.get("name")
    if not isinstance(name, str):
        return "invalid_device"
    if target == "gtx":
        if gpu.get("runtime") != "CUDA" or not re.search(r"\bGTX\b", name, re.I):
            return "expected_gtx"
    elif target == "radeon":
        if gpu.get("runtime") != "ROCm" or not re.search(r"\bRadeon\b", name, re.I):
            return "expected_radeon_rocm"
    else:
        return "wrong_target"
    if not isinstance(engines, dict) or engines.get("budget3d") is not True:
        return "engine_disabled"
    if report.get("status") == "ready" and report.get("generation") == "not_run":
        return "probe_only"
    if report.get("status") != "passed" or report.get("generation") != "passed":
        return "generation_incomplete"
    if report.get("fallback") is not False or report.get("amd_preferred") is not (target == "radeon"):
        return "inconsistent_runtime"
    vertices = report.get("vertices")
    seconds = report.get("seconds")
    if type(vertices) is not int or vertices <= 0:
        return "invalid_vertices"
    if type(seconds) not in (int, float) or seconds <= 0 or (type(seconds) is float and not math.isfinite(seconds)):
        return "invalid_duration"
    return "passed"


def review(path, target):
    if path is None:
        return {"result": "missing"}
    try:
        report = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {"result": "unreadable"}
    result = classify(report, target)
    if result == "passed":
        return {"result": result, "vertices": report["vertices"], "seconds": report["seconds"]}
    return {"result": result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gtx", type=Path, help="GTX gpu.json")
    parser.add_argument("--radeon", type=Path, help="Radeon gpu.json")
    parser.add_argument("--output", type=Path, help="New summary JSON file")
    args = parser.parse_args(argv)
    results = {key: review(getattr(args, key), key) for key in ("gtx", "radeon")}
    passed = all(row["result"] == "passed" for row in results.values())
    text = json.dumps({"both_reports_passed": passed, **results}, indent=2)
    if args.output:
        try:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(text + "\n")
        except OSError as exc:
            parser.error(f"Cannot create summary ({type(exc).__name__})")
    print(text)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
