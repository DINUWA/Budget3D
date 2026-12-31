"""Generate the uninstaller manifest and allocated size from actual archive entries."""
from pathlib import Path, PureWindowsPath
import json
import subprocess
import sys
import zipfile

def entries(zip_exe, archive, kind):
    result = subprocess.run([zip_exe,"l","-ba","-slt","-sccUTF-8","-t"+kind,archive],
                            check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")
    files = {}
    for block in result.replace("\r\n","\n").split("\n\n"):
        if not block.strip():
            continue
        data = dict(line.split(" = ",1) for line in block.splitlines() if " = " in line)
        path = PureWindowsPath(data["Path"])
        if path.anchor or ".." in path.parts or ":" in str(path) or len(str(path)) > 900:
            raise ValueError(f"Unsafe archive path {path}")
        if data.get("Folder") == "+" or data.get("Attributes","").startswith("D"):
            continue
        if path in files:
            raise ValueError(f"Duplicate path {path}")
        files[path] = int(data["Size"])
    return files

def kb(files):
    return 65536 + sum(4 + (v+1023)//1024 for v in files.values())

if __name__ == "__main__":
    tool, studio, models, work = sys.argv[1:]
    work = Path(work)
    app = entries(tool, studio, "7z")
    required = ["Budget3D Studio.exe","resources/app.asar","resources/studio/standalone.flag",
                "resources/studio/backend/ultratex.py","resources/studio/python/python.exe",
                "resources/studio/utx/python_embeded/python.exe","resources/studio/utx/ComfyUI/main.py",
                "resources/studio/third_party/ComfyUI-Ideogram/comfy_extras/nodes_ideogram4.py"]
    for path in required:
        if PureWindowsPath(path) not in app:
            raise ValueError(path)
    if any(p.suffix in {".gguf",".safetensors"} for p in app):
        raise ValueError("Unexpected model in studio.bin")
    weights = entries(tool, models, "zip")
    with zipfile.ZipFile(models) as z:
        if weights != {PureWindowsPath(i.filename):i.file_size for i in z.infolist()} or len(weights) != 45:
            raise ValueError("Unexpected offline model inventory")
    (work/"files.txt").write_text("".join(str(p)+"\n" for p in app), encoding="utf-16")
    sizes = dict(studio=kb(app), models=kb(weights))
    (work/"sizes.json").write_text(json.dumps(sizes))
    print(len(app),"application files,",len(weights),"model files,",sizes,"KiB")
