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

import numpy as np
from plyfile import PlyData


def _quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Hamilton product, arrays shaped (N, 4) as (w, x, y, z)."""
    aw, ax, ay, az = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
    bw, bx, by, bz = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
    return np.stack([
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ], axis=1)


def make_y_up(ply_path, overwrite: bool = True) -> str:
    """Rotate a splat PLY by 180 deg about Z so the model stands upright (+Y up)."""
    ply = PlyData.read(str(ply_path), mmap=False)
    v = ply["vertex"]

    x = np.asarray(v["x"]); y = np.asarray(v["y"]); z = np.asarray(v["z"])
    v["x"], v["y"] = -x, -y          # (x, y, z) -> (-x, -y, z)

    if all(p in v.data.dtype.names for p in ("nx", "ny", "nz")):
        nx = np.asarray(v["nx"]); ny = np.asarray(v["ny"])
        v["nx"], v["ny"] = -nx, -ny

    if all(p in v.data.dtype.names for p in ("rot_0", "rot_1", "rot_2", "rot_3")):
        # 180 deg about Z as a quaternion (w, x, y, z)
        q_flip = np.tile(np.array([0.0, 0.0, 0.0, 1.0]), (len(v), 1))
        q = np.stack([np.asarray(v["rot_0"]), np.asarray(v["rot_1"]),
                      np.asarray(v["rot_2"]), np.asarray(v["rot_3"])], axis=1)
        q_new = _quat_mul(q_flip, q)
        q_new /= np.maximum(np.linalg.norm(q_new, axis=1, keepdims=True), 1e-12)
        # canonical sign so neighbouring splats keep consistent representations
        q_new[q_new[:, 0] < 0] *= -1.0
        v["rot_0"], v["rot_1"] = q_new[:, 0], q_new[:, 1]
        v["rot_2"], v["rot_3"] = q_new[:, 2], q_new[:, 3]

    out = ply_path if overwrite else str(ply_path).replace(".ply", "_yup.ply")
    out = Path(out)
    tmp = out.with_suffix(".ply.tmp")
    PlyData([v], text=ply.text).write(str(tmp))
    del ply, v, q_new, q, q_flip   # release plyfile's mmap before replacing
    tmp.replace(out)
    return str(out)


if __name__ == "__main__":
    import sys
    print(make_y_up(sys.argv[1]))
