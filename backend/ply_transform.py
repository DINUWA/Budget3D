"""Post-process generated Gaussian splat PLYs.

The Budget3D/Idol sampler writes splats in a Y-down frame (the object stands
along -Y, e.g. a character's head is at the negative-Y end). three.js, glTF and
the OBJ/GLB exports are all Y-up, so the model renders upside down everywhere.

`make_y_up()` rotates the whole splat cloud by 180 deg about the Z axis:
(x, y, z) -> (-x, -y, z), which puts the head at +Y without mirroring the view
(a pure in-plane 180 deg turn). Positions, normals and the per-splat rotation
quaternions (rot_0..rot_3 stored as w, x, y, z) are all transformed.
"""

from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from plyfile import PlyData


_CHUNK_SIZE = 32768
_ROTATION = ("rot_0", "rot_1", "rot_2", "rot_3")


def _rotate_vertices(vertices: np.ndarray) -> None:
    fields = vertices.dtype.names
    axes = ["x", "y"]
    if all(name in fields for name in ("nx", "ny", "nz")):
        axes.extend(("nx", "ny"))
    for name in axes:
        np.negative(vertices[name], out=vertices[name])

    if not all(name in fields for name in _ROTATION):
        return
    for start in range(0, len(vertices), _CHUNK_SIZE):
        chunk = vertices[start:start + _CHUNK_SIZE]
        # (0, 0, 0, 1) * (w, x, y, z) = (-z, -y, x, w).
        q = np.empty((len(chunk), 4), dtype=np.float64)
        q[:, 0] = -chunk["rot_3"]
        q[:, 1] = -chunk["rot_2"]
        q[:, 2] = chunk["rot_1"]
        q[:, 3] = chunk["rot_0"]
        q /= np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)
        q[q[:, 0] < 0] *= -1.0
        for index, name in enumerate(_ROTATION):
            chunk[name] = q[:, index]


def make_y_up(ply_path, overwrite: bool = True) -> str:
    """Rotate a splat PLY by 180 deg about Z so the model stands upright (+Y up)."""
    source = Path(ply_path)
    # Copy-on-write mapping avoids the slow per-property binary parser.
    ply = PlyData.read(str(source), mmap="c")
    _rotate_vertices(ply["vertex"].data)
    out = source if overwrite else source.with_name(source.stem + "_yup.ply")
    # Keep the original intact until the complete replacement is closed on Windows.
    temp = NamedTemporaryFile(dir=out.parent, suffix=".ply.tmp", delete=False)
    tmp = Path(temp.name)
    try:
        with temp:
            ply.write(temp)
        del ply  # Release the source mapping before replacing it on Windows.
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return str(out)


if __name__ == "__main__":
    import sys
    print(make_y_up(sys.argv[1]))
