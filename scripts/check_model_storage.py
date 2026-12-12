"""Exercise the installed Model Manager with a local, valid safetensors download."""
import http.server
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path.cwd() / "backend"))
import numpy as np
from safetensors.numpy import save


def exercise():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        os.environ.update(BUDGET3D_MODELS_DIR=str(base / "Custom models"),
                          BUDGET3D_DATA_DIR=str(base / "User data"))
        import app
        import model_manager as manager

        sample = save({"fixture": np.arange(32, dtype=np.float32)})

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(sample)))
                self.end_headers()
                self.wfile.write(sample)

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            manager.HF_PIXAL3D = f"http://127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                path = base / "Custom models/mesh/background_removal/birefnet.safetensors"
                for repair in (False, True):
                    if repair:
                        damaged = bytearray(sample)
                        damaged[-1] ^= 1
                        path.write_bytes(damaged)
                    app.install_model("birefnet", repair=repair)
                    task = manager.TASKS["birefnet"]
                    for _ in range(300):
                        if task.status in ("error", "done"):
                            break
                        time.sleep(0.1)
                    assert task.status == "done", task.error
                    assert path.read_bytes() == sample
                    assert path.with_suffix(".safetensors.sha256").exists()
                    print("Repaired" if repair else "Installed", path.name)
                app.uninstall_model("birefnet")
                assert not path.exists()
                print("Model removed from custom folder")
            finally:
                server.shutdown()


if __name__ == "__main__":
    exercise()
