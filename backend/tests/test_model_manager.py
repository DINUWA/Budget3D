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

    def test_turbo_installs_shared_assets_and_preserves_them_on_removal(self):
        def fake_download(url, dest, cancel_event, on_progress):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"fixture")

        def fake_conversion(cmd, **kwargs):
            folder = Path(cmd[-1]) / "vith16plus_lvd1689m"
            folder.mkdir()
            for item in ("model.safetensors", "preprocessor_config.json", "config.json"):
                if item.endswith(".json"):
                    (folder / item).write_bytes(b"{}")
                else:
                    from safetensors.numpy import save_file
                    import numpy as np
                    save_file({"test": np.ones(1)}, folder / item)
            from unittest.mock import MagicMock
            proc = MagicMock(returncode=0)
            proc.poll.return_value = 0
            proc.__enter__.return_value = proc
            return proc

        with patch.object(model_manager, "_download_file", side_effect=fake_download), \
                patch.object(model_manager.subprocess, "Popen", side_effect=fake_conversion) as convert:
            task = model_manager.start_install("budget3d_turbo")
            for _ in range(100):
                if task.status in ("done", "error"):
                    break
                time.sleep(0.05)
            self.assertEqual(task.status, "done", task.error)
            convert.assert_called_once()
        models = {m["id"]: m for m in model_manager.list_models()}
        self.assertTrue(models["budget3d_turbo"]["installed"])
        self.assertTrue(models["budget3d_shared"]["installed"])
        model_manager.uninstall_model("budget3d_turbo")
        self.assertTrue((self.weights_dir / "flux/vae/config.json").exists())
        self.assertFalse((self.weights_dir / "idol_turbo_lora.safetensors").exists())
