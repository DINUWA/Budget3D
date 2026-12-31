"""Check backend discovery against the packed paths without duplicating 100 GB."""
import os
from pathlib import Path
import sys
import zipfile
from unittest.mock import patch

work = Path(sys.argv[1]).resolve()
runtime = work / "payload/resources/studio"
sys.path.insert(0, str(runtime / "backend"))
os.environ["BUDGET3D_DATA_DIR"] = str(work / "data")
os.environ["BUDGET3D_TRELLIS_ROOT"] = str(runtime)
for key in list(os.environ):
    if key.startswith(("BUDGET3D_ULTRATEX_", "BUDGET3D_DIRECT3D_", "BUDGET3D_MODELS_DIR")):
        del os.environ[key]
paths = {work / "payload" / path for path in (work/"files.txt").read_text(encoding="utf-16").splitlines()}
with zipfile.ZipFile(sys.argv[2]) as z:
    sizes = {runtime / "models" / i.filename:i.file_size for i in z.infolist()}
paths.update(sizes)
dirs = {runtime/"models"}
is_file, is_dir, exists = Path.is_file, Path.is_dir, Path.exists
with patch.object(Path, "is_file", lambda p: p in paths or is_file(p)), \
     patch.object(Path, "is_dir", lambda p: p in dirs or is_dir(p)), \
     patch.object(Path, "exists", lambda p: p in paths or p in dirs or exists(p)):
    import storage_paths as storage
    import model_manager, ideogram, ultratex, trellis, direct3d
    assert storage.MODELS == runtime / "models", storage.MODELS
    for spec in model_manager._model_specs():
        for item in model_manager._items(spec):
            assert sizes.get(item["path"],0) > 0, item["path"]
        print("Found", spec["id"])
    for engine in trellis.ENGINE_WEIGHTS:
        assert trellis.engine_status(engine)["ready"], engine
    assert direct3d.status()["available_stages"] == [512,1024,1536]
    for engine in (direct3d, ideogram, ultratex):
        status = engine.status()
        assert status["ready"], status
        print("Found", engine.__name__, "runtime and weights")
    assert ideogram.status()["magic_prompt"]
