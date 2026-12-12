"""Gaussian PLY -> multi-view RGB-D -> TSDF -> photometric UV texture -> GLB/OBJ.

Run in a subprocess: cancellation releases GPU memory and frozen API builds do
not need PyTorch. Uses the project's plain PyTorch rasterizer; no CUDA compiler.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
from types import SimpleNamespace
import numpy as np

PIPELINE_VERSION = "tsdf-uv-v1"
PRESETS = {
    "draft": {"views": 24, "render_size": 256, "voxel_resolution": 128},
    "standard": {"views": 48, "render_size": 384, "voxel_resolution": 192},
    "high": {"views": 72, "render_size": 512, "voxel_resolution": 256},
}


def read_gaussians(path, device="cuda"):
    """Decode 3DGS log-scales/logit-opacity; preserve the PLY's final frame."""
    import torch
    from plyfile import PlyData
    from splat_render import Splats
    data = PlyData.read(str(path))["vertex"].data
    def columns(names):
        missing = set(names) - set(data.dtype.names)
        if missing:
            raise ValueError(f"Missing Gaussian PLY properties: {sorted(missing)}")
        return np.column_stack([data[n] for n in names]).astype(np.float32)
    xyz = columns(["x", "y", "z"])
    dc = columns([f"f_dc_{i}" for i in range(3)])
    raw_scale = columns([f"scale_{i}" for i in range(3)])
    rotation = columns([f"rot_{i}" for i in range(4)])
    raw_opacity = columns(["opacity"])
    valid = (np.isfinite(np.column_stack([xyz, dc, raw_scale, rotation, raw_opacity])).all(1)
             & (np.linalg.norm(rotation, axis=1) > 1e-8))
    if valid.sum() < 16:
        raise ValueError("Too few finite Gaussians for surface reconstruction")
    def tensor(a):
        return torch.as_tensor(a[valid].copy(), device=device)
    q = tensor(rotation)
    gaussian = SimpleNamespace(xyz=tensor(xyz), features_dc=tensor(dc)[:, None, :],
        scaling=tensor(raw_scale).clamp(-20, 5).exp(),
        rotation=q / q.norm(dim=1, keepdim=True), opacity=tensor(raw_opacity).sigmoid())
    splats = Splats(gaussian)
    core = gaussian.xyz[gaussian.opacity[:, 0] > 0.2].cpu().numpy()
    if len(core) < 16:
        raise ValueError("Too few opaque Gaussians for TSDF fusion")
    low, high = np.quantile(core, [0.005, 0.995], axis=0)
    center = (low + high) * 0.5
    radius = float(np.linalg.norm(high - low) * 0.5)
    if not np.isfinite(radius) or radius < 1e-6:
        raise ValueError("Gaussian object has degenerate bounds")
    return splats, center.astype(np.float32), radius


def cameras(center, radius, count, size, fov=40.0):
    """Fibonacci sphere includes top/bottom and avoids pole singularities."""
    result = []
    focal = size * 0.5 / math.tan(math.radians(fov) * 0.5)
    distance = radius * 1.15 / math.sin(math.radians(fov) * 0.5)
    for i in range(count):
        y = 1 - 2 * (i + 0.5) / count
        angle = i * math.pi * (3 - math.sqrt(5))
        direction = np.array([math.sqrt(1-y*y)*math.cos(angle), y,
                              math.sqrt(1-y*y)*math.sin(angle)], dtype=np.float32)
        position = center + distance * direction
        forward = -direction
        right = np.cross(forward, [0, 1, 0]); right /= np.linalg.norm(right)
        down = np.cross(forward, right)
        extrinsic = np.eye(4)
        extrinsic[:3, :3] = np.stack([right, down, forward])
        extrinsic[:3, 3] = -extrinsic[:3, :3] @ position
        result.append({"position": position, "extrinsic": extrinsic,
                       "K": np.array([[focal, 0, size/2], [0, focal, size/2], [0, 0, 1]]),
                       "size": size, "fov": fov})
    return result


def fuse_views(splats, center, radius, views, voxel_resolution, work_dir, report):
    import open3d as o3d
    from scipy.ndimage import binary_erosion
    from splat_render import render
    # A bounded object volume also works on Windows Open3D builds where the
    # scalable hash-volume integration silently allocates no blocks.
    length = radius * 2.4
    voxel = length / voxel_resolution
    volume = o3d.pipelines.integration.UniformTSDFVolume(
        length=length, resolution=voxel_resolution, sdf_trunc=voxel * 4,
        color_type=o3d.pipelines.integration.TSDFVolumeColorType.RGB8,
        origin=np.asarray(center, dtype=np.float64) - length / 2)
    valid_total = 0
    for i, camera in enumerate(views):
        report("rendering", 0.03 + 0.49 * i / len(views), f"Rendering and fusing view {i+1}/{len(views)}")
        rgb, alpha, depth, std = render(splats, camera["position"], camera["fov"],
                                       size=camera["size"], target=center)
        rgb, alpha, depth, std = [v.cpu().numpy() for v in (rgb, alpha, depth, std)]
        rgb = np.clip(rgb / np.maximum(alpha[..., None], 1e-6), 0, 1)
        valid = ((alpha >= 0.7) & np.isfinite(depth) & (depth > 0)
                 & (std < radius * 0.08) & (depth < radius * 8))
        valid = binary_erosion(valid, iterations=1)
        clean_depth = np.where(valid, depth, 0).astype(np.float32)
        valid_total += int(valid.sum())
        color_image = o3d.geometry.Image(np.ascontiguousarray((rgb * 255).astype(np.uint8)))
        rgbd = o3d.geometry.RGBDImage.create_from_color_and_depth(
            color_image, o3d.geometry.Image(clean_depth), depth_scale=1.0,
            depth_trunc=radius * 8, convert_rgb_to_intensity=False)
        k = camera["K"]; size = camera["size"]
        # Open3D samples integer pixel coordinates; our renderer uses centres +.5.
        intrinsic = o3d.camera.PinholeCameraIntrinsic(size, size, k[0,0], k[1,1], k[0,2]-.5, k[1,2]-.5)
        volume.integrate(rgbd, intrinsic, camera["extrinsic"])
        np.savez(work_dir / f"view_{i:03d}.npz", rgb=rgb.astype(np.float32),
                 depth=clean_depth, alpha=alpha.astype(np.float32))
    report("meshing", 0.54, "Extracting TSDF surface")
    mesh = volume.extract_triangle_mesh()
    if len(mesh.triangles) < 16:
        raise RuntimeError("TSDF produced no usable surface. Try High quality or a denser Gaussian model.")
    mesh.remove_degenerate_triangles(); mesh.remove_duplicated_triangles()
    mesh.remove_duplicated_vertices(); mesh.remove_unreferenced_vertices()
    clusters, counts, areas = mesh.cluster_connected_triangles()
    counts, areas = np.asarray(counts), np.asarray(areas)
    small = (counts < 20) & (areas < areas.sum() * 0.001)
    mesh.remove_triangles_by_mask(small[np.asarray(clusters)])
    mesh.remove_unreferenced_vertices()
    return mesh, {"voxel_size": voxel, "valid_depth_pixels": valid_total}


def export_mesh(ply_path, out_path, quality="standard", texture_size=2048,
                target_faces=50000, report=lambda *args: None):
    """Write textured GLB or ZIP containing OBJ, MTL and PNG texture."""
    import tempfile
    import torch
    from texture_bake import texture_mesh, write_asset
    ply_path, out_path = Path(ply_path), Path(out_path)
    if quality not in PRESETS or texture_size not in (512, 1024, 2048, 4096):
        raise ValueError("Invalid export quality or texture size")
    if not 1000 <= target_faces <= 200000:
        raise ValueError("Target faces must be between 1000 and 200000")
    if out_path.suffix.lower() not in (".glb", ".zip"):
        raise ValueError("Use .glb or .zip (OBJ package)")
    if not torch.cuda.is_available():
        raise RuntimeError("Mesh export requires a CUDA GPU. Check your NVIDIA driver and PyTorch installation.")
    report("loading", 0.01, "Loading Gaussian geometry")
    splats, center, radius = read_gaussians(ply_path)
    splat_count = splats.n
    preset = PRESETS[quality]
    views = cameras(center, radius, preset["views"], preset["render_size"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mesh-", dir=out_path.parent) as directory:
        work = Path(directory)
        mesh, info = fuse_views(splats, center, radius, views, preset["voxel_resolution"], work, report)
        del splats
        torch.cuda.empty_cache()
        report("meshing", 0.57, "Cleaning and simplifying mesh")
        if len(mesh.triangles) > target_faces:
            mesh = mesh.simplify_quadric_decimation(target_faces)
        mesh.remove_degenerate_triangles(); mesh.remove_unreferenced_vertices()
        mesh.compute_vertex_normals()
        asset, bake_info = texture_mesh(mesh, views, work, texture_size, radius, report)
        report("packaging", 0.97, "Packaging textured mesh")
        temporary = work / out_path.name
        write_asset(asset, temporary)
        temporary.replace(out_path)
    info.update(bake_info)
    info.update({"pipeline": PIPELINE_VERSION, "quality": quality, "views": len(views),
                 "splats": splat_count, "vertices": len(asset.vertices), "triangles": len(asset.faces),
                 "texture_size": texture_size, "file": str(out_path), "bytes": out_path.stat().st_size})
    report("done", 1.0, "Export ready")
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--quality", choices=PRESETS, default="standard")
    parser.add_argument("--texture-size", type=int, default=2048)
    parser.add_argument("--target-faces", type=int, default=50000)
    args = parser.parse_args()
    def emit(stage, progress, message):
        print(json.dumps({"stage": stage, "progress": progress, "message": message}), flush=True)
    info = export_mesh(args.source, args.destination, args.quality, args.texture_size, args.target_faces, emit)
    print(json.dumps({"info": info}), flush=True)
