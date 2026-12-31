"""Check indexed triangles before UV unwrapping or normal generation."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def _adjacency(faces, vertex_count):
    # Pack undirected indices into a single sort key. Keep traversal direction.
    n = len(faces)
    a = faces.T.reshape(-1).astype(np.int64)
    b = np.roll(a, -n)
    forward = a < b
    keys = np.minimum(a, b) * vertex_count + np.maximum(a, b)
    del a, b
    order = np.argsort(keys)
    keys = keys[order]
    starts = np.r_[0, np.flatnonzero(keys[1:] != keys[:-1]) + 1]
    counts = np.diff(np.r_[starts, len(keys)])
    pairs = starts[counts == 2]
    i, j = order[pairs], order[pairs + 1]
    unsafe = order[np.repeat(counts != 2, counts)] % n
    return (i % n, j % n, forward[i] == forward[j], unsafe,
            int((counts == 1).sum()), int((counts > 2).sum()))


def _orientation(n, i, j, reverse):
    # A same-direction edge requires opposite flip bits on the two faces.
    # A second graph layer represents the flipped state of each face.
    def components(rows, cols, size):
        graph = coo_matrix((np.ones(len(rows), dtype=bool), (rows, cols)), shape=(size, size))
        return connected_components(graph, directed=False)[1]

    labels = components(i, j, n)
    if not reverse.any():
        return labels, np.zeros(n, bool), np.array([], dtype=int)
    states = components(np.r_[i, i+n], np.r_[j+reverse*n, j+(~reverse)*n], 2*n)
    return labels, states[:n] > states[n:], np.flatnonzero(states[:n] == states[n:])


def _cavity_parity(v, faces, labels, closed):
    """Count enclosing shells using a +Z ray and a half-open edge rule."""
    lo = np.full((len(closed), 3), np.inf)
    hi = -lo
    for indices in faces.T:
        np.minimum.at(lo, labels, v[indices])
        np.maximum.at(hi, labels, v[indices])
    parity = np.zeros(len(closed), bool)
    first = np.full(len(closed), len(faces))
    np.minimum.at(first, labels, np.arange(len(faces)))
    for k in np.flatnonzero(closed):
        parents = closed & (lo < lo[k]).all(axis=1) & (hi > hi[k]).all(axis=1)
        if not parents.any():
            continue
        point = v[faces[first[k]]].mean(axis=0)
        # Cull in the XY projection before evaluating intersections.
        ids = np.flatnonzero(parents[labels])
        for axis in (0, 1):
            above = v[faces[ids], axis] > point[axis]
            ids = ids[above.any(axis=1) & ~above.all(axis=1)]
        a, b, c = (v[idx] - point for idx in faces[ids].T)
        inside = np.zeros(len(ids), bool)
        for p, q in ((a, b), (b, c), (c, a)):
            crosses = (p[:, 1] > 0) != (q[:, 1] > 0)
            det = p[:, 0]*q[:, 1] - q[:, 0]*p[:, 1]
            inside ^= crosses & np.where(q[:, 1] > p[:, 1], det > 0, det < 0)
        normal = np.cross(b-a, c-a)
        distance = np.einsum("ij,ij->i", a, normal)
        parity[k] = np.count_nonzero(inside & (distance * normal[:, 2] > 0)) % 2
    return parity


def validate_mesh(vertices, faces):
    """Return repaired indices and JSON-safe diagnostics without editing vertices."""
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces)
    if (v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all() or
            f.ndim != 2 or f.shape[1] != 3 or not len(f) or f.dtype.kind not in "iu" or
            f.min() < 0 or f.max() >= len(v)):
        raise ValueError("Invalid mesh coordinates or triangle indices")
    # Chunk the float64 calculations for large original-resolution meshes.
    volume = np.empty(len(f))
    valid = np.empty(len(f), dtype=bool)
    center = v.mean(axis=0)
    for start in range(0, len(f), 200000):
        chunk = slice(start, start + 200000)
        a, b, c = (v[idx] for idx in f[chunk].T)
        cross = np.cross(b-a, c-a)
        valid[chunk] = np.any(cross != 0, axis=1)
        volume[chunk] = np.einsum("ij,ij->i", a-center, cross)
    if not valid.any():
        raise ValueError("Mesh contains only degenerate triangles")
    result = f[valid]
    i, j, reverse, unsafe, boundary, nonmanifold = _adjacency(result, len(v))
    labels, flip, conflicts = _orientation(len(result), i, j, reverse)
    del i, j
    signed = np.bincount(labels, weights=np.where(flip, -1., 1.) * volume[valid])
    closed = signed != 0
    closed[labels[unsafe]] = False
    closed[labels[conflicts]] = False
    # Cavity normals should point into the void, not into the solid.
    invert = signed < 0
    if closed.sum() > 1:
        invert ^= _cavity_parity(v, result, labels, closed)
    flip ^= invert[labels]
    flip &= closed[labels]
    result[flip] = result[flip, ::-1]
    return result, dict(degenerate_removed=int((~valid).sum()), faces_flipped=int(flip.sum()),
                        boundary_edges=boundary, non_manifold_edges=nonmanifold,
                        winding_conflicts=int(reverse.sum()), unchecked_components=int((~closed).sum()))
