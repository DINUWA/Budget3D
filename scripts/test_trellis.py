"""Run a real 1024 / 1K TRELLIS test through the app's GPU worker queue."""
import json
import sys
import time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import trellis
from pipeline import Job

output = ROOT / "outputs"
output.mkdir(exist_ok=True)
image = Image.open(ROOT / "test_images/lamp.webp").convert("RGBA")
# The upstream fixture contains two views. Use just its first view.
image = image.crop((0, 0, image.width // 2, image.height))
source = output / "trellis_test_input.png"
image.save(source)
job = Job("trellis_1024_test", {"engine": "trellis2", "image_path": str(source),
    "resolution": 1024, "texture_size": 1024, "offload": True,
    "steps": 12, "seed": 42, "target_faces": 50000})
trellis.start_job(job)
previous = None
started = time.monotonic()
while job.status not in ("done", "error"):
    current = (job.status, int(job.progress * 100))
    if current != previous:
        print(f"{time.monotonic() - started:.0f}s: {current[0]} {current[1]}%", flush=True)
        previous = current
    time.sleep(2)
report = {**job.snapshot(), "elapsed_seconds": round(time.monotonic() - started, 1),
          "output": str(job.output_path) if job.output_path else None}
(output / "trellis_test_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2), flush=True)
sys.exit(0 if job.status == "done" else 1)
