"""Download Budget3D weights from Hugging Face (Windows-safe, no CLI)."""
import sys
from huggingface_hub import hf_hub_download

FILES = [
    ("BudgetAny/Budget3D-Idol", ["budget3d_idol.safetensors", "config.json"]),
    ("BudgetAny/Budget3D-Idol-Turbo", ["budget3d_idol_turbo.safetensors"]),
]
OUT = r"D:\MyProject\Budget3D\third_party\Budget3D\weights"

for repo, files in FILES:
    for f in files:
        print(f"downloading {repo}/{f} ...", flush=True)
        p = hf_hub_download(repo_id=repo, filename=f, local_dir=OUT)
        print(f"  -> {p}", flush=True)
print("ALL DONE")
