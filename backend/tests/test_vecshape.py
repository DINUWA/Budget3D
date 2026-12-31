"""VecShape routing and asset ownership without loading production weights."""
import numpy as np
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model_manager
import vecshape_engine as vec


class VecShapeTests(unittest.TestCase):
    def test_external_encoder_is_never_managed(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "VecShape"
            external = Path(tmp) / "clip_vision" / vec.DINO
            with patch.object(vec, "MODEL_DIR", directory), patch.object(vec, "dino_path", return_value=external):
                spec = model_manager._find_spec("vecshape")
                self.assertEqual({f["path"] for f in spec["files"]}, {directory / n for n in vec.WEIGHTS})

    def test_missing_encoder_uses_managed_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "VecShape"
            local = directory / vec.DINO
            with patch.object(vec, "MODEL_DIR", directory), patch.object(vec, "dino_path", return_value=local):
                spec = model_manager._find_spec("vecshape")
                self.assertIn(local, [f["path"] for f in spec["files"]])
                self.assertFalse(vec.status(Path(sys.executable))["ready"])
                directory.mkdir()
                local.write_bytes(b"partial")
                self.assertIn(vec.DINO, vec.status(Path(sys.executable))["missing_weights"])
                item = next(f for f in spec["files"] if f["path"] == local)
                self.assertFalse(model_manager._present(item))

    def test_surface_grid_extract_faces_outward(self):
        if not (vec.DEPS / "skimage/measure/__init__.py").is_file():
            self.skipTest("vecshape-deps not installed")
        sys.path.insert(0, str(vec.DEPS))
        import torch
        from vecshape_core.mesh import SurfaceGrid

        axis = np.linspace(-1.0, 1.0, 32, dtype=np.float32)
        x, y, z = np.meshgrid(axis, axis, axis, indexing="ij")
        # Positive inside, negative outside (same convention as VecShape's decoded field).
        field = torch.from_numpy(0.5 - np.sqrt(x**2 + y**2 + z**2))
        grid = SurfaceGrid(
            resolution=32, min_resolution=16, tiles_per_axis=2, query_budget=1024,
            spatial_bins=4, bounds=1.0, band_width=0.95, iso_level=0.0,
        )
        mesh = grid.extract(field)
        self.assertGreater(mesh.volume, 0.0)
        self.assertTrue(mesh.is_watertight)

