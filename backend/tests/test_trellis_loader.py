"""Run with the shared runtime (backend/.venv-shared/Scripts/python.exe)."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trellis_worker import load_checkpoint


class CheckpointTests(unittest.TestCase):
    def test_direct_read_preserves_bf16_tensors_and_metadata(self):
        import torch
        from safetensors.torch import save_file
        original = torch.arange(24, dtype=torch.bfloat16).reshape(4, 6)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.safetensors"
            save_file({"weights": original, "empty": torch.empty(0)}, path,
                      metadata={"is_512": "true"})
            state, metadata = load_checkpoint(path)
        self.assertEqual(state["weights"].dtype, torch.bfloat16)
        self.assertTrue(torch.equal(state["weights"], original))
        self.assertEqual(state["empty"].numel(), 0)
        self.assertEqual(metadata, {"is_512": "true"})


if __name__ == "__main__":
    unittest.main()
