import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import app
import ultratex


class UltraTexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for module in (app, app.storage):
            keys = ("OUTPUTS_DIR", "UPLOADS_DIR") if module is app else ("OUTPUTS", "UPLOADS")
            self.enterContext(patch.multiple(module, **dict(zip(keys, (root / "out", root / "in")))))
        self.enterContext(patch.object(app, "JOBS", {}))
        self.enterContext(patch.object(ultratex, "status", return_value={"ready": True, "missing": []}))
        self.client = TestClient(app.app)
        self.files = {"mesh": ("mesh.glb", b"glTFmesh"), "image": ("ref.png", b"ref")}

    def test_texture_graph(self):
        graph = ultratex.graph("ref.png", 2048, 8, 0)
        for key in ("color", "material"):
            self.assertEqual(graph[key]["inputs"]["seed"], 0)
            self.assertEqual(graph[key]["inputs"]["steps"], 8)
        self.assertEqual(graph["bake"]["inputs"]["mr_views"], ["material", 0])
        self.assertEqual(graph["save"]["inputs"]["mesh"], ["bake", 0])

    def test_invalid_inputs(self):
        for data in ({"steps": 0}, {"texture_size": 300}, {"seed": -2}):
            self.assertIn(self.client.post("/api/textures/generate", files=self.files, data=data).status_code, (400, 422))
        self.files["mesh"] = ("bad.glb", b"invalid")
        self.assertEqual(self.client.post("/api/textures/generate", files=self.files).status_code, 400)
        self.assertFalse(app.JOBS)

    def test_publish_and_restore(self):
        def execute(job, work, reference):
            self.assertEqual(reference.read_bytes(), b"ref")
            result = work / "test.glb"
            result.write_bytes(b"glTFresult")
            return result

        with patch.object(ultratex, "_execute", execute), patch.object(ultratex, "start_job", ultratex._run):
            res = self.client.post("/api/textures/generate", files=self.files, data={"seed": 0})
        uid = res.json()["job_id"]
        app.JOBS.clear()
        app._restore_jobs()
        snapshot = self.client.get(f"/api/jobs/{uid}").json()
        self.assertEqual(snapshot["settings"]["seed"], 0)
        self.assertEqual(snapshot["result_format"], "glb")
        self.assertEqual(self.client.get(f"/api/results/{uid}.glb").content, b"glTFresult")
        self.assertTrue((app.UPLOADS_DIR / f"{uid}.png").exists())
