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

        sample = save({"fixture": np.arange(1 << 20, dtype=np.float32)})
        offsets = []
        first = threading.Event()
        release = threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                offset = int(self.headers.get("Range", "bytes=0-")[6:-1])
                offsets.append(offset)
                self.send_response(206 if offset else 200)
                self.send_header("ETag", '"fixture"')
                self.send_header("Content-Length", str(len(sample) - offset))
                if offset:
                    self.send_header("Content-Range", f"bytes {offset}-{len(sample)-1}/{len(sample)}")
                self.end_headers()
                try:
                    if len(offsets) == 1:
                        # Keep the second chunk in flight until the pause is requested.
                        self.wfile.write(sample[:1 << 20])
                        first.set()
                        release.wait(15)
                        offset = 1 << 20
                    self.wfile.write(sample[offset:])
                except ConnectionError:
                    pass

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            manager.HF_PIXAL3D = f"http://127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                path = base / "Custom models/mesh/background_removal/birefnet.safetensors"
                app.install_model("birefnet", repair=False)
                task = manager.TASKS["birefnet"]
                assert first.wait(10), task.error
                # A successful server write only means TCP accepted the bytes.
                # Wait until the client reports writing its first chunk.
                for _ in range(500):
                    if task.progress >= 0.2 or task.status == "error":
                        break
                    time.sleep(0.01)
                assert 0.2 <= task.progress < 1, (task.status, task.error)
                app.pause_model_install("birefnet")
                release.set()
                for _ in range(100):
                    if task.status in ("paused", "error", "done"):
                        break
                    time.sleep(0.1)
                assert task.status == "paused", (task.status, task.error)
                assert not path.exists()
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
                    if not repair:
                        assert len(offsets) == 2 and 0 < offsets[1] < len(sample), offsets
                        print("Resumed from byte", offsets[1])
                    assert path.read_bytes() == sample
                    assert path.with_suffix(".safetensors.sha256").exists()
                    print("Repaired" if repair else "Installed", path.name)
                app.uninstall_model("birefnet")
                assert not path.exists()
                print("Model removed from custom folder")
            finally:
                release.set()
                server.shutdown()


if __name__ == "__main__":
    exercise()
