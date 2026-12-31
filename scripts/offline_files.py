"""Write a UTF-8 7-Zip list, omitting caches, user content and unneeded extensions."""
from pathlib import Path
import os
import sys
import importlib.metadata as md
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

patch = Path(sys.argv[1])
studio = patch / "resources/studio"
ideogram = studio / "third_party/ComfyUI-Ideogram"
comfy = studio / "utx/ComfyUI"
python = studio / "utx/python_embeded"
site = python / "Lib/site-packages"
names = set()

def add(path):
    if path.name in {"extra_model_paths.yaml", "direct_url.json", "pip.ini", ".env"}:
        return
    if path.suffix.lower() in {".pyc", ".pyo", ".log", ".bak", ".whl", ".download", ".safetensors", ".ckpt", ".gguf", ".pt"}:
        return
    names.add(str(path.relative_to(patch)))

def tree(folder, skip=()):
    for directory, dirs, files in os.walk(folder):
        current = Path(directory)
        dirs[:] = [d for d in dirs if d not in (".git", ".github", "__pycache__", ".cache", ".venv", ".ci")
                   and not (current == folder and d in skip) and not (current/d).is_symlink()]
        for file in files:
            add(current/file)

for app in (ideogram, comfy):
    tree(app, {"models","custom_nodes","user","input","output","temp","tests","tests-unit","docs","script_examples"})
for node in ("ComfyUI-GGUF", "comfyui_ultratex_modular"):
    tree(comfy/"custom_nodes"/node)
for path in python.iterdir():
    if path.suffix in {".dll",".exe",".pyd","._pth",".zip",".txt",".cat"}:
        add(path)
for sub in ("include", "libs"):
    tree(python/sub)
packages = {canonicalize_name(d.name): d for d in md.distributions(path=[str(site)]) if d.name}
todo = ["triton-windows", "xatlas", "torchvision", "torchaudio", "setuptools", "packaging",
        "opencv-python", "huggingface-hub", "rtree", "timm", "ftfy", "numpy", "scipy", "imageio"]
for req in (comfy, comfy/"custom_nodes/ComfyUI-GGUF", comfy/"custom_nodes/comfyui_ultratex_modular"):
    for line in (req/"requirements.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            todo.append(Requirement(line).name)
used = set()
while todo:
    name = canonicalize_name(todo.pop())
    if name in used:
        continue
    used.add(name)
    if name not in packages:
        print("Unavailable dependency:",name)
        continue
    dist = packages[name]
    for item in dist.files or []:
        if ".." not in item.parts and "__pycache__" not in item.parts:
            path = site / item
            if path.is_file():
                add(path)
    for dependency in dist.requires or []:
        dep = Requirement(dependency)
        if not dep.marker or dep.marker.evaluate({"python_version":"3.12","extra":""}):
            todo.append(dep.name)
for item in ("torch", "triton", "gguf", "moderngl", "trimesh", "comfyui_frontend_package"):
    if str((site/item/"__init__.py").relative_to(patch)) not in names:
        raise RuntimeError(item)
for item in ("utx/ComfyUI/main.py", "utx/python_embeded/python.exe", "third_party/ComfyUI-Ideogram/.python-deps/comfy_aimdo/control.py"):
    if str((studio/item).relative_to(patch)) not in names:
        raise RuntimeError(item)
print(len(names),"runtime files")
Path(sys.argv[2]).write_text("\n".join(sorted(names))+"\n", encoding="utf-8")
