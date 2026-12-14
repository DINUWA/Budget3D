"""Check Phase 13 preview evidence. This cannot approve public distribution."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

# Studio's embedded Python runs with -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_gpu_trials import review

BUILD = "phase13-preview"
PACKAGE = {"Phase13Installer", "RuntimeArchive"}
INSTALLED = {
    "WindowsApps", "Budget3D Studio.exe", "Uninstall.exe", ".budget3d-preview",
    "resources\\app.asar", "resources\\studio\\standalone.flag",
    "resources\\studio\\python\\python.exe", "Desktop", "StartMenu", "StudioWindow",
    "PackagedBackend", "BackendHealth", "OverlayIntegrity",
}
TRACKED = {"Windows11x64", "InstallationPath", "SamplePreserved", "ManagedFiles"}
REQUIRED = {
    "Package": PACKAGE,
    "Before": PACKAGE | {"Windows11x64", "NoPreviousRegistration", "NoPreviousDesktop",
                         "NoPreviousStartMenu", "NoPreviousDefaultApp"},
    "Running": TRACKED | INSTALLED,
    "Repaired": TRACKED | INSTALLED | {"MatchingBaseline"},
    "Removed": TRACKED | {"MatchingBaseline", "RegistrationRemoved", "DesktopRemoved",
                          "StartMenuRemoved", "UninstallerRemoved", "ProcessesStopped"},
}


def validate(report, step):
    if not isinstance(report, dict) or report.get("step") != step or report.get("build") != BUILD:
        return "wrong_step_or_build"
    checks = report.get("checks")
    if (report.get("passed") is not True or not isinstance(checks, dict)
            or not REQUIRED[step].issubset(checks) or any(v is not True for v in checks.values())):
        return "failed_or_missing_checks"
    if step in ("Running", "Repaired", "Removed"):
        for key in ("locationHash", "sampleHash"):
            if not re.fullmatch("[a-fA-F0-9]{64}", str(report.get(key, ""))):
                return "missing_baseline_hash"
        count = 0 if step == "Removed" else 91677
        inv = report.get("inventory")
        if not isinstance(inv, dict):
            return "missing_inventory"
        for key in ("managedFilesPresent", "managedFilesExpected"):
            if type(inv.get(key)) is not int or inv[key] != count:
                return "wrong_inventory"
        if count and (type(inv.get("changedOverlayFiles")) is not int or inv["changedOverlayFiles"]):
            return "overlay_mismatch"
    return "passed"


def lifecycle(folder):
    results = {}
    baseline = None
    last = None
    for step in REQUIRED:
        files = list(folder.glob(step + "-*.json"))
        if len(files) != 1:
            results[step] = "ambiguous" if files else "missing"
            continue
        try:
            row = json.loads(files[0].read_text(encoding="utf-8-sig"))
            results[step] = validate(row, step)
            if results[step] != "passed":
                continue
            stamp = datetime.fromisoformat(row["utc"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError
        except (OSError, KeyError, ValueError, AttributeError, RecursionError):
            results[step] = "unreadable"
            continue
        # The package may have been checked separately on the build PC.
        if step == "Package":
            continue
        if last and stamp <= last:
            results[step] = "out_of_order"
            continue
        last = stamp
        if step == "Running":
            baseline = row
        elif step in ("Repaired", "Removed"):
            if not baseline or any(row[k] != baseline[k] for k in ("locationHash", "sampleHash")):
                results[step] = "baseline_mismatch"
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--gtx", type=Path)
    parser.add_argument("--radeon", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    windows = lifecycle(args.reports)
    gpu = {k: review(getattr(args, k), k, verify=True) for k in ("gtx", "radeon")}
    complete = all(v == "passed" for v in windows.values()) and all(
        v["result"] == "passed" for v in gpu.values())
    result = {"build": BUILD, "windows": windows, "gpu": gpu, "trial_evidence_complete": complete,
              "distribution": "internal_only"}
    text = json.dumps(result, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            file.write(text + "\n")
    print(text)
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
