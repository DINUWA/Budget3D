"""Inventory shipped Python distributions and check paths in the notices index."""
import argparse
from email.parser import BytesHeaderParser
import json
from pathlib import Path


def audit(root):
    index = json.loads((root / "Notices/Runtime-Index.json").read_text("utf8"))
    rows = []
    missing = []
    for key in ("notices", "pythonMetadata"):
        for relative in index[key]:
            path = root / relative
            if not path.is_relative_to(root) or ".." in path.parts or not path.is_file():
                missing.append(relative)
                continue
            if key == "notices":
                continue
            with path.open("rb") as stream:
                meta = BytesHeaderParser().parse(stream)
            licenses = [x.split(" :: ")[-1] for x in meta.get_all("Classifier", [])
                        if x.startswith("License ::")]
            label = meta.get("License-Expression") or ", ".join(licenses) or meta.get("License", "")
            rows.append(dict(name=str(meta["Name"]), version=str(meta["Version"]),
                             license=str(label).strip()[:160] or "Unspecified", path=relative))
    if missing or not rows:
        raise ValueError(f"Missing inventory entries ({len(missing)}) {missing[:5]}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("installation", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    packages = audit(args.installation.resolve())
    with args.report.open("x", encoding="utf8") as output:
        json.dump(packages, output, ensure_ascii=False, indent=2)
    print(len(packages), "Python distributions across installed runtimes")
    print(sum(p["license"] == "Unspecified" for p in packages), "without a license label")
