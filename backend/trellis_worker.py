"""Isolated, local TRELLIS.2 / Pixal3D generation using ComfyUI's native offload stack."""
import argparse
import gc
import json
import logging
import os
import sys
import time
from pathlib import Path

import storage_paths as storage

ROOT = Path(__file__).resolve().parents[1]
COMFY = ROOT / "third_party/ComfyUI"


def report(stage, progress, **extra):
    print("TRELLIS_EVENT " + json.dumps({"status": stage, "progress": progress, **extra}), flush=True)


def load_checkpoint(path):
    # Windows can crash inside torch storage slicing for mmap-backed checkpoints.
    # Read tensor bytes directly instead; no weight or precision conversion.
    from safetensors import safe_open
    logging.info("Loading %s with safetensors pread", Path(path).name)
    with safe_open(str(path), framework="pt", device="cpu", backend="pread") as checkpoint:
        return checkpoint.get_tensors(), checkpoint.metadata()


def run(options):
    started = time.monotonic()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    report("preprocessing", 0.01)
    # Keep Comfy's imports separate from backend/app.py (which shares a name
    # with Comfy's app package). Nothing is served on a network port.
    sys.path.insert(0, str(COMFY))
    sys.argv = [str(COMFY / "main.py"), "--use-pytorch-cross-attention", "--disable-dynamic-vram",
                "--disable-pinned-memory", "--disable-comfy-compiler", "--reserve-vram", "1.0"]
    if options.offload:
        sys.argv += ["--lowvram"]
    else:
        sys.argv += ["--highvram"]
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TORCH_HOME"] = str(storage.DATA / ".runtime-cache/torch")
    import comfy.options
    comfy.options.enable_args_parsing()
    import torch
    report("preprocessing", 0.02)
    import numpy as np
    import trimesh
    import psutil
    from PIL import Image, ImageOps
    import comfy.sd
    import comfy.ops
    import comfy.storage
    import comfy.clip_vision
    import comfy.bg_removal_model
    import comfy.model_management as mm
    import comfy.utils
    from nodes import common_ksampler
    from comfy_extras.nodes_bg_removal import RemoveBackground
    from comfy_extras.nodes_custom_sampler import CFGOverride
    from comfy_extras.nodes_images import ImageCropToMask
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3, RescaleCFG
    from comfy_extras.nodes_trellis2 import (
        Trellis2Conditioning, Pixal3DConditioning, Pixal3DMultiViewConditioning,
        EmptyTrellis2LatentStructure, VaeDecodeStructureTrellis2,
        Trellis2ShapeStage, Trellis2UpsampleStage, Trellis2TextureStage,
        VaeDecodeShapeTrellis, VaeDecodeTextureTrellis,
    )
    from comfy_extras.nodes_mesh_postprocess import (
        BakeTextureFromVoxel, ApplyTextureToMesh, DecimateMesh, UnwrapMesh, MeshSmoothNormals, RemeshMesh)
    from comfy_extras.nodes_save_3d import mesh_item_to_glb_bytes

    if options.check:
        print(json.dumps({"torch": torch.__version__, "cuda": torch.cuda.is_available(),
                          "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}))
        return

    if options.engine == "trellis2" and options.resolution not in (512, 1024):
        raise ValueError("TRELLIS.2 only supports 512 or 1024 resolution")

    models = storage.mesh_models(ROOT)

    class TrellisLinearOps(comfy.ops.manual_cast):
        # Adopt the tensors read from disk instead of allocating a second full
        # set of linear weights. Keep small, non-checkpoint tensors on CPU.
        class Linear(comfy.ops.manual_cast.Linear):
            def __init__(self, in_features, out_features, bias=True, device=None, dtype=None):
                super().__init__(in_features, out_features, bias, device="meta", dtype=dtype)

            def _load_from_state_dict(self, state_dict, prefix, local_metadata,
                                      strict, missing_keys, unexpected_keys, error_msgs):
                super()._load_from_state_dict(
                    state_dict, prefix, {**local_metadata, "assign_to_params_buffers": True},
                    strict, missing_keys, unexpected_keys, error_msgs)

    def load_model(filename):
        path = models / "diffusion_models" / filename
        state, metadata = load_checkpoint(path)
        comfy.storage.annotate_state_dict(state, str(path))
        is_quantized = any(k.endswith(".comfy_quant") for k in state)
        # Quantized INT8 convrot weights must keep ComfyUI's mixed_precision_ops.
        model_options = {} if is_quantized else {"custom_operations": TrellisLinearOps}
        model = comfy.sd.load_diffusion_model_state_dict(state, metadata=metadata, model_options=model_options)
        if model is None:
            raise RuntimeError(f"Unsupported diffusion model checkpoint: {filename}")
        if any(parameter.is_meta for parameter in model.model.parameters()):
            raise RuntimeError(f"Checkpoint did not populate all model weights: {filename}")
        return model

    def release():
        mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()

    def prepare_view(image_path, pad_factor, bg_model=None):
        image = ImageOps.exif_transpose(Image.open(image_path)).convert("RGBA")
        rgba = np.asarray(image, dtype=np.float32) / 255.0
        rgb_t = torch.from_numpy(rgba[:, :, :3]).unsqueeze(0).contiguous()
        if bg_model is not None:
            mask_t = RemoveBackground.execute(bg_model, rgb_t).result[0]
        else:
            alpha = rgba[:, :, 3]
            if float(alpha.max()) <= 0.0:
                raise ValueError("The image is completely transparent")
            # Preserve scale/framing for already-masked black-bg renders when opaque.
            if (float(alpha.min()) >= 0.99 and pad_factor > 1.0
                    and max(rgba[0, 0, :3].max(), rgba[0, -1, :3].max(),
                            rgba[-1, 0, :3].max(), rgba[-1, -1, :3].max()) < 0.05):
                side = max(image.width, image.height)
                if image.width != image.height:
                    canvas = Image.new("RGB", (side, side), (0, 0, 0))
                    canvas.paste(image.convert("RGB"), ((side - image.width) // 2, (side - image.height) // 2))
                    rgb_t = torch.from_numpy(np.asarray(canvas, dtype=np.float32) / 255.0).unsqueeze(0).contiguous()
                return comfy.utils.common_upscale(
                    rgb_t.movedim(-1, 1), 1024, 1024, "lanczos", "disabled"
                ).movedim(1, -1)
            mask_t = torch.from_numpy(alpha).unsqueeze(0).contiguous()
        return ImageCropToMask.execute(rgb_t, mask_t, 1024, 1024, pad_factor, 0, "#000000").result[0]

    stage_base = [0.12, 0.31]
    progress_stage = ["sampling"]
    def progress(value, total, preview=None, node_id=None, **kwargs):
        report(progress_stage[0], stage_base[0] + stage_base[1] * value / max(total, 1))
    comfy.utils.set_progress_bar_global_hook(progress)

    def sample(model, latent, positive, negative, cfg, shift, base, span):
        stage_base[:] = [base, span]
        progress_stage[0] = "sampling" if base < .6 else "texturing"
        patched = ModelSamplingSD3().patch(model, shift)[0]
        if cfg > 1:
            patched = RescaleCFG().patch(patched, 0.7 if shift == 5 else 0.5)[0]
        return common_ksampler(patched, options.seed, options.steps, cfg, "euler", "normal",
                               positive, negative, latent)[0]

    def patch_pixal(model, *, shift=None, cfg_override_start=None, rescale=None):
        patched = model
        if cfg_override_start is not None:
            patched = CFGOverride.execute(patched, 1.0, cfg_override_start, 1.0).result[0]
        if rescale is not None:
            patched = RescaleCFG().patch(patched, rescale)[0]
        if shift is not None:
            patched = ModelSamplingSD3().patch(patched, shift)[0]
        return patched

    def sample_pixal(model, latent, positive, negative, *, steps, cfg, scheduler, stage, base, span):
        stage_base[:] = [base, span]
        progress_stage[0] = stage
        return common_ksampler(model, options.seed, steps, cfg, "euler", scheduler,
                               positive, negative, latent)[0]

    with torch.inference_mode():
        report("preprocessing", 0.03)
        bg_model = None
        if options.remove_bg:
            bg_path = models / "background_removal/birefnet.safetensors"
            if not bg_path.exists():
                raise FileNotFoundError(f"Background removal model not found: {bg_path}")
            bg_sd, _ = load_checkpoint(bg_path)
            bg_model = comfy.bg_removal_model.load_background_removal_model(bg_sd)
            del bg_sd
            if bg_model is None:
                raise RuntimeError("Failed to initialize BiRefNet background removal model")

        is_pixal = options.engine in ("pixal3d", "pixal3d_multiview")
        pad_factor = 1.1 if is_pixal else 1.0

        view_names = []
        if options.engine == "pixal3d_multiview":
            raw_views = {"front": options.front, "left": options.left,
                         "back": options.back, "right": options.right}
            view_tensors = {}
            for name, path in raw_views.items():
                if path:
                    view_tensors[name] = prepare_view(path, pad_factor, bg_model=bg_model)
                    view_names.append(name)
            if not view_tensors:
                raise ValueError("pixal3d_multiview requires at least one view image")
        else:
            tensor = prepare_view(options.image, pad_factor, bg_model=bg_model)

        if bg_model is not None:
            del bg_model
            release()

        encoder_state, _ = load_checkpoint(models / "clip_vision/dino_v3_L_naf_fp32.safetensors")
        encoder = comfy.clip_vision.load_clipvision_from_sd(encoder_state, prefix="", convert_keys=False)
        del encoder_state

        fov = options.fov
        if options.engine == "trellis2":
            positive, negative = Trellis2Conditioning.execute(encoder, tensor).result
            del tensor
        elif options.engine == "pixal3d":
            fov = 49.13 if fov is None else fov
            positive, negative = Pixal3DConditioning.execute(encoder, tensor, fov).result
            del tensor
        else:
            fov = 20.0 if fov is None else fov
            positive, negative = Pixal3DMultiViewConditioning.execute(
                encoder, fov,
                front=view_tensors.get("front"),
                left=view_tensors.get("left"),
                back=view_tensors.get("back"),
                right=view_tensors.get("right"),
            ).result
            del view_tensors

        del encoder
        release()
        report("sampling", 0.12)

        shape_vae = comfy.sd.VAE(sd=load_checkpoint(models / "vae/budget3d_trellis_shape_vae.safetensors")[0])
        if options.engine == "trellis2":
            model = load_model("budget3d_trellis_shape_bf16.safetensors")
            latent = EmptyTrellis2LatentStructure.execute(1)[0]
            latent = sample(model, latent, positive, negative, 7.5, 5, .12, .12)
            voxel = VaeDecodeStructureTrellis2.execute(latent, shape_vae, "64" if options.resolution == 1024 else "32")[0]
            shape_pos, shape_neg, latent = Trellis2ShapeStage.execute(positive, negative, voxel).result
            latent = sample(model, latent, shape_pos, shape_neg, 7.5, 3, .27, .22)
            del model, voxel, shape_pos, shape_neg
            release()
            report("decoding", .50)
            mesh, subdivisions = VaeDecodeShapeTrellis.execute(latent, shape_vae).result
            del shape_vae
            release()
            report("texturing", .62)
            texture_model = load_model(f"budget3d_trellis_texture_{options.resolution}_bf16.safetensors")
            tex_pos, tex_neg, texture_latent = Trellis2TextureStage.execute(positive, negative, latent).result
            texture_latent = sample(texture_model, texture_latent, tex_pos, tex_neg, 1, 3, .63, .16)
            del texture_model, latent, tex_pos, tex_neg, positive, negative
            release()
        else:
            ckpt_name = ("pixal3d_multiview_int8_convrot.safetensors"
                         if options.engine == "pixal3d_multiview"
                         else "pixal3d_int8_convrot.safetensors")
            model = load_model(ckpt_name)
            struct_steps = max(1, min(options.steps, 12))
            shape_steps = options.steps
            upsample_steps = max(1, min(options.steps, 12))
            tex_steps = max(1, min(options.steps, 12))

            struct_model = patch_pixal(model, shift=5.0, cfg_override_start=0.667, rescale=0.7)
            latent = EmptyTrellis2LatentStructure.execute(1)[0]
            latent = sample_pixal(struct_model, latent, positive, negative,
                                  steps=struct_steps, cfg=7.5, scheduler="normal",
                                  stage="sampling", base=0.12, span=0.10)
            del struct_model

            voxel = VaeDecodeStructureTrellis2.execute(latent, shape_vae, "32")[0]
            shape_pos, shape_neg, latent = Trellis2ShapeStage.execute(positive, negative, voxel).result
            del voxel
            shape_model = patch_pixal(model, shift=None, cfg_override_start=0.769, rescale=0.5)
            latent = sample_pixal(shape_model, latent, shape_pos, shape_neg,
                                  steps=shape_steps, cfg=7.5, scheduler="normal",
                                  stage="sampling", base=0.22, span=0.20)
            del shape_pos, shape_neg

            if options.resolution >= 1024:
                up_pos, up_neg, latent = Trellis2UpsampleStage.execute(
                    positive, negative, latent, shape_vae, options.resolution
                ).result
                latent = sample_pixal(shape_model, latent, up_pos, up_neg,
                                      steps=upsample_steps, cfg=7.5, scheduler="simple",
                                      stage="sampling", base=0.42, span=0.14)
                del up_pos, up_neg
            del shape_model

            report("decoding", 0.56)
            mesh, subdivisions = VaeDecodeShapeTrellis.execute(latent, shape_vae).result
            del shape_vae
            release()

            report("texturing", 0.64)
            tex_pos, tex_neg, texture_latent = Trellis2TextureStage.execute(positive, negative, latent).result
            texture_latent = sample_pixal(model, texture_latent, tex_pos, tex_neg,
                                          steps=tex_steps, cfg=1.0, scheduler="normal",
                                          stage="texturing", base=0.65, span=0.15)
            del model, latent, tex_pos, tex_neg, positive, negative
            release()

        report("texturing", .80)
        texture_vae = comfy.sd.VAE(sd=load_checkpoint(models / "vae/budget3d_trellis_texture_vae.safetensors")[0])
        colors = VaeDecodeTextureTrellis.execute(texture_latent, texture_vae, subdivisions)[0]
        del texture_vae, texture_latent, subdivisions
        release()
        report("exporting", .86)
        progress_stage[0] = "exporting"
        # Decimate and UV-unwrap on the compute device via ComfyUI's torch mesh nodes;
        # trimesh/xatlas did both single-threaded on the CPU (the 86% stall).
        raw_triangles = int(mesh.faces[0].shape[0])
        if options.clean_surface:
            stage_base[:] = [.86, .02]
            mesh = RemeshMesh.PREPARE_CLASS_CLONE(None).execute(
                mesh, 512, {"sign_mode": "solid", "fill": 20.0, "qef": False},
                1.0, 0.0, False, 4, 0.005, 20000000).result[0]
        if options.target_faces and raw_triangles > options.target_faces:
            stage_base[:] = [.86, .03]
            mesh = DecimateMesh.PREPARE_CLASS_CLONE(None).execute(
                mesh, options.target_faces, {"placement_mode": "midpoint"}).result[0]
        # Validate before UV seams split shared edges and before normals are baked.
        from mesh_validation import validate_mesh
        from comfy_extras.nodes_save_3d import get_mesh_batch_item
        vertices, faces, *_ = get_mesh_batch_item(mesh, 0)
        repaired, validation = validate_mesh(vertices.cpu().numpy(), faces.cpu().numpy())
        if validation["faces_flipped"] or validation["degenerate_removed"]:
            mesh.faces = torch.as_tensor(repaired, device=faces.device, dtype=faces.dtype).unsqueeze(0)
            if mesh.face_counts is not None:
                mesh.face_counts[0] = len(repaired)
            mesh.normals = mesh.tangents = None
        del vertices, faces, repaired
        # Save geometry before UV/baking, so a failed bake remains diagnosable.
        debug_dir = Path(options.output).parent / "trellis_debug"
        debug_dir.mkdir(exist_ok=True)
        trimesh.Trimesh(mesh.vertices[0].cpu().numpy(), mesh.faces[0].cpu().numpy(), process=False).export(
            str(debug_dir / (Path(options.output).stem + ".ply")))
        stage_base[:] = [.89, .07]
        mesh = UnwrapMesh.PREPARE_CLASS_CLONE(None).execute(
            mesh, "pec", options.texture_size, 1, 0.0).result[0]
        if options.smooth_normals:
            # Weld coincident UV-seam positions when averaging normals, so atlas
            # chart boundaries do not become visible shading seams in Blender.
            mesh = MeshSmoothNormals.execute(mesh, 180.0)[0]
        stage_base[:] = [.96, .02]
        base, metallic, roughness = BakeTextureFromVoxel.execute(mesh, colors, options.texture_size).result
        mesh = ApplyTextureToMesh.execute(mesh, base, metallic, roughness)[0]
        output = Path(options.output)
        temporary = output.with_suffix(".glb.partial")
        temporary.write_bytes(mesh_item_to_glb_bytes(mesh, 0))
        temporary.replace(output)
        info = {"engine": options.engine, "resolution": options.resolution, "texture_size": options.texture_size,
                "offload": options.offload, "precision": "int8_convrot" if is_pixal else "bf16",
                "seed": options.seed, "steps": options.steps, "remove_bg": options.remove_bg,
                "mesh_validation": validation,
                "raw_triangles": raw_triangles, "triangles": int(mesh.faces[0].shape[0]),
                "smooth_normals": options.smooth_normals,
                "clean_surface": options.clean_surface,
                "remesh_resolution": 512 if options.clean_surface else None,
                "seconds": round(time.monotonic() - started, 1),
                "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2),
                "peak_reserved_vram_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2),
                "peak_process_ram_gb": round(psutil.Process().memory_info().peak_wset / 2**30, 2)}
        if is_pixal:
            info["fov"] = fov
        if view_names:
            info["views"] = view_names
        output.with_suffix(".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
        report("done", 1, info=info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--engine", choices=("trellis2", "pixal3d", "pixal3d_multiview"), default="trellis2")
    parser.add_argument("--image")
    parser.add_argument("--front")
    parser.add_argument("--left")
    parser.add_argument("--back")
    parser.add_argument("--right")
    parser.add_argument("--output")
    parser.add_argument("--resolution", type=int, choices=(512, 1024, 1536), default=1024)
    parser.add_argument("--texture-size", type=int, choices=(1024, 2048, 4096), default=2048)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fov", type=float, default=None)
    parser.add_argument("--target-faces", type=int, default=200000)
    parser.add_argument("--remove-bg", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--smooth-normals", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--clean-surface", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--offload", action=argparse.BooleanOptionalAction, default=True)
    options = parser.parse_args()
    if not options.check:
        if not options.output:
            parser.error("--output is required for generation")
        if options.engine == "pixal3d_multiview":
            if not any((options.front, options.left, options.back, options.right)):
                parser.error("pixal3d_multiview requires at least one of --front, --left, --back, --right")
        elif not options.image:
            parser.error("--image is required for single-view generation")
    run(options)
