"""UV atlas and visibility-aware, robust least-squares photometric color baking."""
from __future__ import annotations
import io
import zipfile
import numpy as np


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1/2.4) - 0.055)


def uv_samples(vertices, faces, uv, size):
    """Rasterize UV triangles at texel centres, returning surface positions/normals IDs."""
    positions = np.zeros((size, size, 3), dtype=np.float32)
    face_map = np.full((size, size), -1, dtype=np.int32)
    bary_map = np.zeros((size, size, 2), dtype=np.float32)
    pixel_uv = uv * [size, -size] + [-0.5, size - 0.5]
    for face_id, face in enumerate(faces):
        a, b, c = pixel_uv[face]
        low = np.maximum(np.floor(np.minimum(np.minimum(a, b), c)).astype(int), 0)
        high = np.minimum(np.ceil(np.maximum(np.maximum(a, b), c)).astype(int), size - 1)
        if (low > high).any():
            continue
        yy, xx = np.mgrid[low[1]:high[1]+1, low[0]:high[0]+1]
        denominator = (b[1]-c[1])*(a[0]-c[0]) + (c[0]-b[0])*(a[1]-c[1])
        if abs(denominator) < 1e-10:
            continue
        w0 = ((b[1]-c[1])*(xx-c[0]) + (c[0]-b[0])*(yy-c[1])) / denominator
        w1 = ((c[1]-a[1])*(xx-c[0]) + (a[0]-c[0])*(yy-c[1])) / denominator
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w0 + w1 <= 1 + 1e-6)
        y, x = yy[inside], xx[inside]
        w0, w1 = w0[inside], w1[inside]
        positions[y, x] = (w0[:, None]*vertices[face[0]] + w1[:, None]*vertices[face[1]]
                           + (1-w0-w1)[:, None]*vertices[face[2]])
        bary_map[y, x] = np.column_stack([w0, w1])
        face_map[y, x] = face_id
    mask = face_map >= 0
    return mask, positions[mask], face_map[mask], bary_map[mask]


def mesh_depth(scene, camera):
    """Camera-z, not Euclidean ray length; same pixel centres as splat rendering."""
    import open3d as o3d
    size, k, e = camera["size"], camera["K"], camera["extrinsic"]
    y, x = np.mgrid[:size, :size]
    direction = np.stack([(x+.5-k[0,2])/k[0,0], (y+.5-k[1,2])/k[1,1], np.ones_like(x)], -1)
    direction = direction @ e[:3, :3]
    origin = np.broadcast_to(camera["position"], direction.shape)
    rays = np.concatenate([origin, direction], -1).astype(np.float32)
    return scene.cast_rays(o3d.core.Tensor(rays))["t_hit"].numpy()


def project_samples(points, normals, camera, images, surface_depth, radius):
    from scipy.ndimage import map_coordinates
    e, k, size = camera["extrinsic"], camera["K"], camera["size"]
    p = points @ e[:3,:3].T + e[:3,3]
    z = p[:,2]
    x = p[:,0] / np.maximum(z, 1e-8)*k[0,0] + k[0,2] - .5
    y = p[:,1] / np.maximum(z, 1e-8)*k[1,1] + k[1,2] - .5
    coords = np.stack([y, x])
    def sample(image, order=1):
        return map_coordinates(image, coords, order=order, mode="constant", cval=0, prefilter=False)
    observed = sample(images["depth"], order=0)
    visible_depth = sample(surface_depth, order=0)
    alpha = sample(images["alpha"])
    direction = camera["position"] - points
    direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1e-8)
    cosine = (normals * direction).sum(1)
    tolerance = radius * .02 + z / k[0,0] * 2
    visible = ((z > 0) & (x >= 0) & (x < size-1) & (y >= 0) & (y < size-1)
               & (cosine > .1) & (alpha > .7) & (observed > 0)
               & (np.abs(observed-z) < radius*.08)
               & (np.abs(visible_depth-z) < tolerance))
    weight = np.where(visible, cosine.clip(0, 1)**4 * alpha, 0).astype(np.float32)
    rgb = np.column_stack([sample(images["rgb"][..., c]) for c in range(3)])
    return srgb_to_linear(rgb), weight


def texture_mesh(mesh, views, work, size, radius, report):
    import open3d as o3d
    import trimesh
    import xatlas
    from PIL import Image
    from scipy.ndimage import distance_transform_edt

    report("unwrapping", .60, "Unwrapping UV atlas")
    vertices = np.asarray(mesh.vertices, dtype=np.float32)
    faces = np.asarray(mesh.triangles, dtype=np.uint32)
    normals = np.asarray(mesh.vertex_normals, dtype=np.float32)
    atlas = xatlas.Atlas()
    atlas.add_mesh(vertices, faces, normals)
    pack = xatlas.PackOptions(); pack.resolution = size; pack.padding = 4
    atlas.generate(pack_options=pack)
    mapping, triangles, uv = atlas[0]
    vertices, normals = vertices[mapping], normals[mapping]
    mask, points, face_ids, bary = uv_samples(vertices, triangles, uv, size)
    if len(points) == 0:
        raise RuntimeError("UV atlas has no rasterizable surface")
    sample_normals = (normals[triangles[face_ids, 0]] * bary[:, :1]
                      + normals[triangles[face_ids, 1]] * bary[:, 1:]
                      + normals[triangles[face_ids, 2]] * (1 - bary.sum(1, keepdims=True)))
    sample_normals /= np.maximum(np.linalg.norm(sample_normals, axis=1, keepdims=True), 1e-8)
    del bary
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(mesh))
    mean = np.zeros((len(points), 3), dtype=np.float32)
    supported = np.zeros(len(points), dtype=bool)
    # The first pass solves weighted photometric least squares in linear light.
    # The second is a Huber IRLS step, suppressing inconsistent views and seams.
    for iteration in range(2):
        total = np.zeros_like(mean)
        weights = np.zeros(len(points), dtype=np.float32)
        for i, camera in enumerate(views):
            report("baking", .64 + .29*(iteration*len(views)+i)/(2*len(views)),
                   f"Baking texture pass {iteration+1}/2, view {i+1}/{len(views)}")
            with np.load(work / f"view_{i:03d}.npz") as source:
                images = {key: source[key] for key in source.files}
            if iteration == 0:
                depth = mesh_depth(scene, camera)
                np.save(work / f"mesh_depth_{i:03d}.npy", depth)
            else:
                depth = np.load(work / f"mesh_depth_{i:03d}.npy")
            for start in range(0, len(points), 65536):
                batch = slice(start, start+65536)
                rgb, w = project_samples(points[batch], sample_normals[batch], camera, images, depth, radius)
                if iteration:
                    residual = np.sqrt(((rgb-mean[batch])**2).mean(1))
                    w *= np.minimum(1, .06 / np.maximum(residual, 1e-8))
                total[batch] += rgb * w[:, None]
                weights[batch] += w
        supported = weights > 1e-8
        mean[supported] = total[supported] / weights[supported, None]
    coverage = float(supported.mean())
    if coverage < .5:
        raise RuntimeError(f"Only {coverage:.0%} of UV surface has reliable views. Try High quality.")
    report("baking", .94, "Filling unseen texels and padding UV seams")
    texture = np.zeros((size, size, 3), dtype=np.uint8)
    texture[mask] = np.clip(linear_to_srgb(mean)*255 + .5, 0, 255).astype(np.uint8)
    known = np.zeros((size, size), dtype=bool); known[mask] = supported
    # Fill missing texels within their own chart before extending island gutters.
    assignment = getattr(atlas, "get_mesh_vertex_assignment", None)
    if assignment is None:  # Older xatlas bindings shipped this misspelling.
        assignment = atlas.get_mesh_vertex_assignement
    _atlas_ids, chart_ids = assignment(0)
    sample_charts = chart_ids[triangles[face_ids, 0]]
    chart_map = np.full((size, size), -1, dtype=np.int32); chart_map[mask] = sample_charts
    for chart in np.unique(sample_charts[~supported]):
        island = chart_map == chart
        source = known & island
        if not source.any():
            # Entirely unseen islands get a neutral material, never an unrelated chart's colors.
            texture[island] = 128
            continue
        yy, xx = np.nonzero(island)
        region = (slice(yy.min(), yy.max()+1), slice(xx.min(), xx.max()+1))
        nearest = distance_transform_edt(~source[region], return_distances=False, return_indices=True)
        image = texture[region]; holes = island[region] & ~known[region]
        image[holes] = image[tuple(nearest[:, holes])]
    nearest = distance_transform_edt(~mask, return_distances=False, return_indices=True)
    texture[~mask] = texture[tuple(nearest[:, ~mask])]
    material = trimesh.visual.material.PBRMaterial(name="Budget3D_Baked",
        baseColorTexture=Image.fromarray(texture), metallicFactor=0, roughnessFactor=1,
        baseColorFactor=[255, 255, 255, 255], doubleSided=True)
    asset = trimesh.Trimesh(vertices=vertices, faces=triangles, vertex_normals=normals,
        visual=trimesh.visual.texture.TextureVisuals(uv=uv, material=material), process=False)
    warnings = []
    if coverage < .98:
        warnings.append(f"{1-coverage:.1%} of UV texels lacked reliable views and were filled.")
    return asset, {"texture_coverage": coverage, "warnings": warnings}


def write_asset(asset, path):
    """OBJ is always packaged with its portable relative MTL/texture references."""
    if path.suffix.lower() == ".glb":
        path.write_bytes(asset.export(file_type="glb"))
        return
    if path.suffix.lower() != ".zip":
        raise ValueError("Expected .glb or .zip")
    obj = io.StringIO()
    obj.write("mtllib material.mtl\no Budget3D\n")
    for v in asset.vertices:
        obj.write("v %.8g %.8g %.8g\n" % tuple(v))
    for uv in asset.visual.uv:
        obj.write("vt %.8g %.8g\n" % tuple(uv))
    for n in asset.vertex_normals:
        obj.write("vn %.8g %.8g %.8g\n" % tuple(n))
    obj.write("usemtl Budget3D_Baked\n")
    for face in asset.faces + 1:
        obj.write("f " + " ".join(f"{v}/{v}/{v}" for v in face) + "\n")
    image = io.BytesIO(); asset.visual.material.baseColorTexture.save(image, format="PNG")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("model.obj", obj.getvalue())
        package.writestr("material.mtl", "newmtl Budget3D_Baked\nKd 1 1 1\nKa 0 0 0\nKs 0 0 0\nd 1\nillum 1\nmap_Kd texture.png\n")
        package.writestr("texture.png", image.getvalue())
