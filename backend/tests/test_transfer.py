import io
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model_manager as manager
import model_transfer as transfer


class Response(io.BytesIO):
    def __init__(self, content, status=200, **headers):
        super().__init__(content)
        self.status = status
        self.headers = {"ETag": '"v1"', "Content-Length": str(len(content)), **headers}


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "asset.bin"
        self.stop = threading.Event()
        self.url = "https://example.invalid/asset"

    def fetch(self, response, report=lambda *_: None):
        with patch("urllib.request.urlopen", return_value=response) as request:
            transfer.download(self.url, self.path, self.stop, report)
        return request.call_args.args[0]

    def test_partial_resume_and_local_corruption(self):
        part = b"a" * (1 << 20)
        self.stop.paused = True
        with self.assertRaisesRegex(RuntimeError, "Cancelled"):
            self.fetch(Response(part + b"tail"), lambda n, _: self.stop.set() if n else None)
        self.stop.clear()
        req = self.fetch(Response(b"tail", 206, **{"Content-Range": "bytes 1048576-1048579/1048580"}))
        self.assertEqual(req.get_header("Range"), "bytes=1048576-")
        self.assertEqual(self.path.read_bytes(), part + b"tail")
        self.assertTrue(transfer.valid(self.path, self.stop))
        self.path.write_bytes(part + b"bad!")
        self.assertFalse(transfer.valid(self.path, self.stop))

    def test_restart_if_server_ignores_range(self):
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            self.fetch(Response(b"old", **{"Content-Length": "9"}))
        self.fetch(Response(b"new"))
        self.assertEqual(self.path.read_bytes(), b"new")

    def test_bad_digest_preserves_previous_file(self):
        self.path.write_bytes(b"old")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.fetch(Response(b"new", **{"X-Linked-Etag": "0"*64}))
        self.assertEqual(self.path.read_bytes(), b"old")

    def test_disk_preflight(self):
        with patch.object(transfer, "free_bytes", return_value=0):
            with self.assertRaisesRegex(RuntimeError, "disk"):
                self.fetch(Response(b"body"))
        self.assertFalse(self.path.exists())

    def test_repair_and_guard_dependencies(self):
        self.fetch(Response(b"ok"))
        self.path.write_bytes(b"no")
        specs = [{"id": name, "name": name, "files": [{"path": self.path, "url": self.url,
                  "label": "file"}], "requires": deps}
                 for name, deps in [("base", []), ("child", ["base"])]]
        with patch.object(manager, "_model_specs", return_value=specs), patch.object(manager, "TASKS", {}), \
                patch("urllib.request.urlopen", return_value=Response(b"ok")):
            with self.assertRaisesRegex(RuntimeError, "child"):
                manager.uninstall_model("base")
            task = manager.start_install("base", repair=True)
            for _ in range(200):
                if task.status in ("done", "error"):
                    break
                time.sleep(0.01)
            self.assertEqual(task.status, "done", task.error)
            self.assertEqual(self.path.read_bytes(), b"ok")


    def test_worker_pause_resume_over_http(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        payload = b"abc" * (1 << 20)
        received = []
        first = threading.Event()
        release = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                offset = int(self.headers.get("Range", "bytes=0-")[6:-1])
                received.append(offset)
                self.send_response(206 if offset else 200)
                self.send_header("Content-Length", str(len(payload) - offset))
                self.send_header("ETag", '"stable"')
                if offset:
                    self.send_header("Content-Range", f"bytes {offset}-{len(payload)-1}/{len(payload)}")
                self.end_headers()
                if not offset:
                    first.set()
                    release.wait(5)
                try:
                    self.wfile.write(payload[offset:])
                except ConnectionError:
                    pass

        def wait_for(task, status):
            for _ in range(500):
                if task.status in (status, "error"):
                    break
                time.sleep(0.01)
            self.assertEqual(task.status, status, task.error)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            spec = {"id": "test", "files": [{"path": self.path, "label": "test",
                    "url": f"http://127.0.0.1:{server.server_port}/model"}]}
            try:
                with patch.object(manager, "_model_specs", return_value=[spec]), patch.object(manager, "TASKS", {}):
                    task = manager.start_install("test")
                    self.assertTrue(first.wait(5))
                    # Let the client start reading the first chunk before requesting a pause.
                    time.sleep(0.1)
                    manager.pause_install("test")
                    release.set()
                    wait_for(task, "paused")
                    wait_for(manager.start_install("test"), "done")
                    self.assertEqual(received, [0, 1 << 20])
                    self.assertEqual(self.path.read_bytes(), payload)
            finally:
                release.set()
                server.shutdown()
