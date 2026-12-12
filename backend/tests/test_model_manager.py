import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import app
import model_manager
import pipeline


class ModelManagerApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.weights_dir = self.root / "budget3d_weights"
        self.models_dir = self.root / "comfy_models"
        self.weights_dir.mkdir()
        self.models_dir.mkdir()
        self.client = TestClient(app.app)

        self.p_w = patch.object(model_manager.pipeline_mod, "WEIGHTS_DIR", self.weights_dir)
        self.p_m = patch.object(model_manager.trellis, "MODELS", self.models_dir)
        self.p_r = patch.object(model_manager.trellis, "ROOT", self.root)
        self.p_t = patch.object(model_manager, "TASKS", {})
        self.p_j = patch.object(app, "JOBS", {})
        for p in (self.p_w, self.p_m, self.p_r, self.p_t, self.p_j):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.temp.cleanup)

    def test_list_install_and_uninstall_model(self):
        res = self.client.get("/api/models")
        self.assertEqual(res.status_code, 200)
        models = res.json()["models"]
        biref = next(m for m in models if m["id"] == "birefnet")
        self.assertFalse(biref["installed"])

        def fake_download(url, dest, cancel_event, on_progress):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"fake-weights")
            on_progress(12, 12)

        with patch.object(model_manager, "_download_file", side_effect=fake_download):
            inst = self.client.post("/api/models/birefnet/install")
            self.assertEqual(inst.status_code, 200)
            for _ in range(40):
                after = self.client.get("/api/models").json()["models"]
                biref_after = next(m for m in after if m["id"] == "birefnet")
                if biref_after["task"] and biref_after["task"]["status"] == "done":
                    break
                time.sleep(0.05)

        self.assertTrue(biref_after["installed"])
        self.assertEqual(biref_after["size_bytes"], 12)

        # Active generation job blocks uninstall
        busy = pipeline.Job("busy", {})
        busy.status = "sampling"
        app.JOBS["busy"] = busy
        blocked = self.client.delete("/api/models/birefnet")
        self.assertEqual(blocked.status_code, 409)
        app.JOBS.clear()

        uninst = self.client.delete("/api/models/birefnet")
        self.assertEqual(uninst.status_code, 200)
        self.assertFalse((self.models_dir / "background_removal/birefnet.safetensors").exists())

    def test_unknown_model_returns_404(self):
        self.assertEqual(self.client.post("/api/models/nonexistent/install").status_code, 404)
        self.assertEqual(self.client.delete("/api/models/nonexistent").status_code, 404)
