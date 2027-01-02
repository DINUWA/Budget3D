"""GPU integration check through the actual FastAPI export lifecycle.

Usage: backend/.venv-shared/Scripts/python.exe scripts/check_mesh_export.py
Requires the existing outputs/avocado_test.ply fixture (or --source another.ply).
"""
import argparse
import io
import json
from pathlib import Path
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    from fastapi.testclient import TestClient
    import app
    import pipeline
    from export_jobs import ExportManager
    import trimesh

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "outputs" / "avocado_test.ply")
    parser.add_argument("--quality", choices=["draft", "standard", "high"], default="standard")
    parser.add_argument("--format", choices=["glb", "obj"], default="glb")
    parser.add_argument("--texture-size", type=int, default=2048)
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.exists():
        parser.error(f"Source not found: {source}")
    job = pipeline.Job("export-smoke", {}); job.status = "done"; job.output_path = source
    app.JOBS[job.job_id] = job
    request = {"job_id": job.job_id, "quality": args.quality, "format": args.format,
               "texture_size": args.texture_size, "target_faces": 50000}
    with TestClient(app.app) as client:
        start = time.monotonic()
        response = client.post("/api/exports", json=request)
        response.raise_for_status()
        export_id = response.json()["export_id"]
        previous = None
        while time.monotonic() - start < 1200:
            state = client.get(f"/api/exports/{export_id}").json()
            if state["stage"] != previous:
                print(state["stage"], state["message"], flush=True); previous = state["stage"]
            if state["status"] in ("done", "error", "cancelled"):
                break
            time.sleep(.5)
        if state["status"] != "done":
            raise RuntimeError(state)
        download = client.get(f"/api/exports/{export_id}/download")
        download.raise_for_status()
        if args.format == "glb":
            mesh = trimesh.load(io.BytesIO(download.content), file_type="glb", force="mesh", process=False)
            assert mesh.visual.kind == "texture"
            assert mesh.visual.material.baseColorTexture.size == (args.texture_size, args.texture_size)
            assert len(mesh.faces) > 0
        else:
            with zipfile.ZipFile(io.BytesIO(download.content)) as package:
                assert set(package.namelist()) == {"model.obj", "material.mtl", "texture.png"}
                assert b"map_Kd texture.png" in package.read("material.mtl")
                assert b"vt " in package.read("model.obj")
        # Restart the cache manager; the exact request must reattach without a worker.
        app.EXPORTS = ExportManager(app.OUTPUTS_DIR / "exports")
        cached = client.post("/api/exports", json=request).json()
        assert cached["export_id"] == export_id and cached["status"] == "done"
        print(json.dumps({"seconds": round(time.monotonic()-start, 2), "bytes": len(download.content),
                          "info": state["info"], "cache_restart": "passed"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
