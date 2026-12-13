import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from plyfile import PlyData

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ply_transform as transform


class OrientationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "sample.ply"
        self.path.write_bytes(
            b"ply\nformat ascii 1.0\ncomment keep\nelement vertex 1\n"
            b"property float x\nproperty float y\nproperty float z\n"
            b"property uchar red\nend_header\n1 -2 3 42\n"
        )

    def test_optional_rotation_and_non_overwrite(self):
        original = self.path.read_bytes()
        result = transform.make_y_up(self.path, overwrite=False)
        self.assertEqual(Path(result), self.root / "sample_yup.ply")
        self.assertEqual(self.path.read_bytes(), original)
        ply = PlyData.read(result)
        self.assertEqual(ply.comments, ["keep"])
        self.assertEqual(tuple(ply["vertex"].data[0]), (-1, 2, 3, 42))

    def test_binary_rotation_across_chunks(self):
        count = transform._CHUNK_SIZE + 3
        fields = ["x", "y", "z", "nx", "ny", "nz", *transform._ROTATION]
        data = np.zeros(count, dtype=[(name, "f4") for name in fields])
        data["nx"], data["ny"], data["nz"] = 1, 2, 3
        data["rot_0"], data["rot_1"], data["rot_2"], data["rot_3"] = 1, 2, 3, 4
        data["rot_3"][-2] = -4
        data[-1] = tuple([0] * len(fields))
        from plyfile import PlyElement
        PlyData([PlyElement.describe(data, "vertex")]).write(str(self.path))
        transform.make_y_up(self.path)
        result = PlyData.read(str(self.path), mmap=False)["vertex"].data
        self.assertEqual(tuple(result[0])[3:6], (-1, -2, 3))
        for index in (0, transform._CHUNK_SIZE):
            np.testing.assert_allclose(tuple(result[index])[6:], np.array([4, 3, -2, -1]) / np.sqrt(30))
        np.testing.assert_allclose(tuple(result[-2])[6:], np.array([4, -3, 2, 1]) / np.sqrt(30))
        self.assertEqual(tuple(result[-1])[6:], (0, 0, 0, 0))

    def test_failed_write_or_replace_preserves_source_and_other_files(self):
        original = self.path.read_bytes()
        other = self.root / "sample.ply.tmp"
        other.write_bytes(b"keep")
        for cls, method in ((PlyData, "write"), (Path, "replace")):
            with self.subTest(method=method), patch.object(cls, method, side_effect=OSError("busy")):
                with self.assertRaisesRegex(OSError, "busy"):
                    transform.make_y_up(self.path)
                self.assertEqual(self.path.read_bytes(), original)
                self.assertEqual(other.read_bytes(), b"keep")
                self.assertEqual(set(self.root.iterdir()), {self.path, other})
