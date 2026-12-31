import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mesh_validation import validate_mesh


class MeshValidationTests(unittest.TestCase):
    def setUp(self):
        self.v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        self.f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], np.int32)

    def test_partial_flip_and_degenerate(self):
        f = np.vstack([self.f, [0, 1, 1]])
        f[0] = f[0, ::-1]
        fixed, report = validate_mesh(self.v, f)
        np.testing.assert_array_equal(fixed, self.f)
        self.assertEqual(report["faces_flipped"], 1)
        self.assertEqual(report["degenerate_removed"], 1)
        self.assertEqual(validate_mesh(self.v, fixed)[1]["faces_flipped"], 0)

    def test_separate_inverted_shell_and_cavity(self):
        v = np.vstack([self.v, self.v+2, self.v*.1+.1])
        correct = np.vstack([self.f, self.f+4, self.f[:, ::-1]+8])
        f = correct.copy()
        f[4:8] = f[4:8, ::-1]
        for source in (f, correct[:, ::-1], correct):
            np.testing.assert_array_equal(validate_mesh(v, source)[0], correct)

    def test_open_or_nonmanifold_is_reported_without_guessing(self):
        for f, key in [(self.f[:3], "boundary_edges"),
                       (np.vstack([self.f, self.f[0]]), "non_manifold_edges")]:
            fixed, report = validate_mesh(self.v, f)
            self.assertGreater(report[key], 0)
            self.assertGreater(report["unchecked_components"], 0)
            np.testing.assert_array_equal(fixed, f)

    def test_invalid_input(self):
        for v, f in [(self.v, self.f+1), (self.v*np.nan, self.f), (self.v, np.array([[0, 0, 0]]))]:
            with self.assertRaises(ValueError):
                validate_mesh(v, f)
