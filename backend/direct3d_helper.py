"""Helper running in Budget3D's shared runtime for BiRefNet cutout, coarse remesh, and decimate/normals."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import storage_paths as storage

ROOT = Path(os.environ.get("BUDGET3D_TRELLIS_ROOT", Path(__file__).resolve().parents[1]))
COMFY = ROOT / "third_party/ComfyUI"


def _boot_comfy(use_gpu: bool = True) -> None:
    sys.path.insert(0, str(COMFY))
    sys.argv = [
        str(COMFY / "main.py"),
        "--use-pytorch-cross-attention",
        "--disable-dynamic-vram",
        "--disable-pinned-memory",
        "--disable-comfy-compiler",
        "--reserve-vram",
        "1.0",
        "--lowvram" if use_gpu else "--cpu",
    ]
    import comfy.options

    comfy.options.enable_args_parsing()


def _load_checkpoint(path: Path):
    from safetensors import safe_open

    with safe_open(str(path), framework="pt", device="cpu", backend="pread") as checkpoint:
        return checkpoint.get_tensors(), checkpoint.metadata()


def _has_meaningful_alpha(image) -> bool:
    if image.mode != "RGBA":
        return False
    extrema = image.getextrema()
    if len(extrema) < 4:
        return False
    lo, hi = extrema[3]
    return lo < 255 and hi > 0


def _to_comfy_mesh(mesh_path: Path):
    import numpy as np
    import torch
    import trimesh
    from comfy_api.latest import Types

    loaded = trimesh.load(str(mesh_path), force="mesh", process=False)
    if isinstance(loaded, trimesh.Scene):
        loaded = loaded.dump(concatenate=True)
    if not isinstance(loaded, trimesh.Trimesh) or len(loaded.faces) == 0 or len(loaded.vertices) == 0:
        raise ValueError(f"Coarse mesh contains no triangles: {mesh_path.name}")
    verts = np.ascontiguousarray(loaded.vertices, dtype=np.float32)
    faces = np.ascontiguousarray(loaded.faces, dtype=np.int32)
    return Types.MESH(
        vertices=torch.from_numpy(verts).unsqueeze(0),
        faces=torch.from_numpy(faces).unsqueeze(0),
    ), int(faces.shape[0])


def cmd_prep(args: argparse.Namespace) -> None:
    _boot_comfy(use_gpu=True)
    import gc
    import numpy as np
    import torch
    from PIL import Image, ImageOps
    import comfy.bg_removal_model
    import comfy.model_management as mm
    from comfy_extras.nodes_bg_removal import RemoveBackground
    from comfy_extras.nodes_mesh_postprocess import RemeshMesh
    from comfy_extras.nodes_save_3d import mesh_item_to_glb_bytes

    result: dict[str, object] = {}

    if args.image_in and args.image_out:
        im = ImageOps.exif_transpose(Image.open(args.image_in)).convert("RGBA")
        if _has_meaningful_alpha(im):
            im.save(args.image_out)
            result["bg_removed"] = False
        elif args.remove_bg:
            bg_path = storage.mesh_models(ROOT) / "background_removal/birefnet.safetensors"
            if not bg_path.is_file():
                raise FileNotFoundError(f"BiRefNet model not found: {bg_path}")
            bg_sd, _ = _load_checkpoint(bg_path)
            bg_model = comfy.bg_removal_model.load_background_removal_model(bg_sd)
            del bg_sd
            if bg_model is None:
                raise RuntimeError("Failed to load BiRefNet background removal model")
            rgb_np = np.asarray(im, dtype=np.float32)[..., :3] / 255.0
            rgb_t = torch.from_numpy(rgb_np).unsqueeze(0).contiguous()
            with torch.inference_mode():
                mask_t = RemoveBackground.execute(bg_model, rgb_t).result[0]
            del bg_model
            mm.unload_all_models()
            gc.collect()
            mm.soft_empty_cache()

            alpha = (mask_t.squeeze(0).clamp(0.0, 1.0).cpu().numpy() * 255.0).round().astype(np.uint8)
            rgba = np.asarray(im).copy()
            rgba[..., 3] = alpha
            Image.fromarray(rgba, mode="RGBA").save(args.image_out)
            result["bg_removed"] = True
        else:
            im.save(args.image_out)
            result["bg_removed"] = False

    if args.mesh_in and args.mesh_out:
        mesh, raw_faces = _to_comfy_mesh(Path(args.mesh_in))
        result["coarse_triangles"] = raw_faces
        if args.clean_coarse:
            with torch.inference_mode():
                mesh = RemeshMesh.PREPARE_CLASS_CLONE(None).execute(
                    mesh,
                    512,
                    {"sign_mode": "solid", "fill": 20.0, "qef": False},
                    1.0,
                    0.0,
                    False,
                    4,
                    0.005,
                    20000000,
                ).result[0]
            out_path = Path(args.mesh_out)
            out_path.write_bytes(mesh_item_to_glb_bytes(mesh, 0))
            result["cleaned_triangles"] = int(mesh.faces[0].shape[0])
            mm.unload_all_models()
            gc.collect()
            mm.soft_empty_cache()

    print("HELPER_RESULT " + json.dumps(result), flush=True)


def cmd_post(args: argparse.Namespace) -> None:
    _boot_comfy(use_gpu=True)
    import torch
    from comfy_extras.nodes_mesh_postprocess import DecimateMesh, MeshSmoothNormals
    from comfy_extras.nodes_save_3d import mesh_item_to_glb_bytes

    mesh, raw_faces = _to_comfy_mesh(Path(args.mesh_in))
    with torch.inference_mode():
        if args.target_faces > 0 and raw_faces > args.target_faces:
            mesh = DecimateMesh.PREPARE_CLASS_CLONE(None).execute(
                mesh, args.target_faces, {"placement_mode": "midpoint"}
            ).result[0]
        if args.smooth_normals:
            mesh = MeshSmoothNormals.execute(mesh, 180.0)[0]

    final_faces = int(mesh.faces[0].shape[0])
    out_path = Path(args.mesh_out)
    tmp_path = out_path.with_suffix(".glb.partial")
    tmp_path.write_bytes(mesh_item_to_glb_bytes(mesh, 0))
    tmp_path.replace(out_path)
    print(
        "HELPER_RESULT " + json.dumps({"raw_triangles": raw_faces, "triangles": final_faces}),
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    prep = sub.add_parser("prep")
    prep.add_argument("--image-in")
    prep.add_argument("--image-out")
    prep.add_argument("--remove-bg", action="store_true")
    prep.add_argument("--mesh-in")
    prep.add_argument("--mesh-out")
    prep.add_argument("--clean-coarse", action="store_true")

    post = sub.add_parser("post")
    post.add_argument("--mesh-in", required=True)
    post.add_argument("--mesh-out", required=True)
    post.add_argument("--target-faces", type=int, default=500000)
    post.add_argument("--smooth-normals", action="store_true")

    args = parser.parse_args()
    if args.cmd == "prep":
        cmd_prep(args)
    else:
        cmd_post(args)


if __name__ == "__main__":
    main()
