"""Build the offline model payload using the application's model inventory."""
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
target = root / "releases" / ("v" + json.loads((root / "frontend/package.json").read_bytes())["version"])
base = root / "models"
os.environ["BUDGET3D_MODELS_DIR"] = str(base)
os.environ.pop("BUDGET3D_DIRECT3D_MODELS", None)
import model_manager
import vecshape_engine
import ideogram
import ultratex

hub = root / "Budget3D Studio/resources/studio/hub"

def snapshot(name):
    repo = hub / ("models--" + name)
    return repo / "snapshots" / (repo / "refs/main").read_text().strip()

def inventory():
    sources = {
        "budget3d/idol": snapshot("speridlabs--idol"),
        "budget3d/flux": snapshot("black-forest-labs--FLUX.2-klein-4B"),
        "budget3d": root / "third_party/Budget3D/weights",
        "mesh": root / "third_party/ComfyUI/models",
        "Direct3D-V3": ultratex.COMFY / "custom_nodes/ComfyUI-Direct3D-V3/models/Direct3D-V3",
    }
    files = {}
    for spec in model_manager._model_specs():
        for item in spec["files"] + spec.get("aux_files", []):
            path = item["path"]
            key = path.relative_to(base).as_posix()
            for prefix, source in sources.items():
                if key.startswith(prefix + "/") and not path.is_file():
                    path = source / key[len(prefix)+1:]
                    break
            if key == "budget3d/idol_turbo_lora.safetensors" and not path.is_file():
                path = snapshot("speridlabs--idol-turbo") / path.name
            files[key] = path.resolve()
    # Package the shared encoder under the portable model root, never an E: path.
    files["VecShape/" + vecshape_engine.DINO] = vecshape_engine.dino_path()
    for path in ideogram.model_paths().values():
        files[path.relative_to(base).as_posix()] = path
    for folder, name in [("diffusion_models", ultratex.UNET), ("text_encoders", ultratex.CLIP),
                         ("vae", ultratex.VAE), ("background_removal", ultratex.BG),
                         ("ultratex", ultratex.DECODER), *(("loras", n) for n in ultratex.LORAS.values())]:
        files[f"ultratex/{folder}/{name}"] = ultratex.COMFY / "models" / folder / name
    for key, path in files.items():
        size = path.stat().st_size
        if key.endswith(".json"):
            json.loads(path.read_bytes())
        elif size < 100000:
            raise ValueError(f"Missing or incomplete {key}")
        elif key.endswith(".safetensors"):
            with path.open("rb") as f:
                n = int.from_bytes(f.read(8), "little")
                if not 0 < n < 100000000:
                    raise ValueError(key)
                header = json.loads(f.read(n))
                if 8+n+max(v["data_offsets"][1] for k,v in header.items() if k != "__metadata__") != size:
                    raise ValueError(key)
    return files

class Sink:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()
    def write(self, data):
        self.digest.update(data)
        return self.stream.write(data)
    def flush(self):
        self.stream.flush()

if __name__ == "__main__":
    files = inventory()
    size = sum(p.stat().st_size for p in files.values())
    print(len(files), "files", size, "bytes")
    target.mkdir(parents=True, exist_ok=True)
    part = target / "model.bin.partial"
    if (target / "model.bin").exists():
        raise FileExistsError("model.bin")
    with part.open("xb") as stream:
        sink = Sink(stream)
        with zipfile.ZipFile(sink, "w", allowZip64=True) as archive:
            for name, path in files.items():
                print(name, flush=True)
                with path.open("rb") as source, archive.open(name, "w", force_zip64=True) as out:
                    while data := source.read(8*1024*1024):
                        out.write(data)
    with zipfile.ZipFile(part) as archive:
        if {i.filename:i.file_size for i in archive.infolist()} != {k:p.stat().st_size for k,p in files.items()}:
            raise ValueError("Incomplete payload")
    part.rename(target / "model.bin")
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(sink.digest.hexdigest())
    print(sink.digest.hexdigest())
