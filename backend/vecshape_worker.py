"""Offline single-view VecShape generation in Studio's existing mesh runtime."""
import argparse
import gc
import json
import sys
from pathlib import Path

import storage_paths as storage
from trellis_worker import COMFY, ROOT, load_checkpoint, report
from vecshape_engine import DEPS, MODEL_DIR, dino_path

if __name__ == "__main__":
    report("preprocessing", .01)

sys.path.insert(0, str(DEPS))
import torch
from PIL import Image, ImageOps
from torchvision.transforms import functional as TF
from transformers import Dinov2Config, Dinov2Model

from vecshape_core.decoder import ShapeVAEDecoder
from vecshape_core.mesh import SurfaceGrid
from vecshape_core.vecset_dit import VecSetDiT
from vecshape_core.velocity_prediction_sampler import sample_velocity


def config(name):
    return json.loads((ROOT / "backend/vecshape_core" / name).read_bytes())


def release():
    gc.collect()
    torch.cuda.empty_cache()


def load_weights(model, path, stage, start, end):
    # Even safe_open(..., backend="pread") can charge the entire mapping
    # against Windows commit. Use one bounded buffer for the two FP32 assets.
    half = {f"{name}.{key}" for name, layer in model.named_modules()
            if isinstance(layer, torch.nn.Linear) for key, _ in layer.named_parameters()}
    expected = model.state_dict()
    state = {}
    last_progress = start
    with path.open("rb") as stream:
        header_size = int.from_bytes(stream.read(8), "little")
        if not 0 < header_size <= 4 * 1024**2:
            raise ValueError(f"Bad safetensors header in {path.name}")
        items = json.loads(stream.read(header_size))
        items.pop("__metadata__", None)
        if items.keys() != expected.keys():
            raise ValueError(f"Unexpected checkpoint keys in {path.name}")
        total = path.stat().st_size - stream.tell()
        loaded = 0
        buffer = memoryview(bytearray(max(t.numel() for t in expected.values()) * 4))
        for name, spec in sorted(items.items(), key=lambda pair: pair[1]["data_offsets"][0]):
            shape = expected[name].shape
            size = expected[name].numel() * 4
            if (spec["dtype"] != "F32" or spec["shape"] != list(shape)
                    or spec["data_offsets"] != [loaded, loaded + size]):
                raise ValueError(f"Invalid tensor {name} in {path.name}")
            if stream.readinto(buffer[:size]) != size:
                raise ValueError(f"Incomplete checkpoint {path.name}")
            tensor = torch.frombuffer(buffer[:size], dtype=torch.float32).view(shape)
            # Blocking transfer finishes before the next read reuses the buffer.
            state[name] = tensor.to("cuda", dtype=torch.float16 if name in half else tensor.dtype)
            loaded += size
            progress = start + (end - start) * loaded / total
            if progress - last_progress >= .005:
                report(stage, progress)
                last_progress = progress
        if loaded != total:
            raise ValueError(f"Unexpected checkpoint length in {path.name}")
    model.load_state_dict(state, strict=True, assign=True)
    return model.eval().requires_grad_(False).cuda()


def foreground(image):
    sys.path.insert(0, str(COMFY))
    sys.argv = [str(COMFY / "main.py"), "--lowvram", "--disable-dynamic-vram",
                "--disable-pinned-memory", "--use-pytorch-cross-attention"]
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.bg_removal_model
    import comfy.model_management as mm
    weights, _ = load_checkpoint(storage.mesh_models(ROOT) / "background_removal/birefnet.safetensors")
    bg = comfy.bg_removal_model.load_background_removal_model(weights)
    rgb = TF.to_tensor(image.convert("RGB")).permute(1, 2, 0).unsqueeze(0).contiguous()
    mask = bg.encode_image(rgb)[0].float().cpu().clamp(0, 1)
    image.putalpha(TF.to_pil_image(mask).resize(image.size))
    mm.unload_all_models()


def prepare(path, remove_bg):
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
    if remove_bg and image.getchannel("A").getextrema()[0] == 255:
        foreground(image)
        release()
    box = image.getchannel("A").getbbox()
    if not box:
        raise ValueError("No visible foreground. Check the image or disable background removal.")
    image = image.crop(box)
    side = max(image.size)
    canvas = Image.new("RGB", (side, side), "white")
    canvas.paste(image, ((side-image.width)//2, (side-image.height)//2), image.getchannel("A"))
    pixels = TF.to_tensor(canvas.resize((1024, 1024), Image.Resampling.BILINEAR))[None]
    return TF.normalize(TF.resize(pixels, [518, 518], antialias=True),
                        (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)).cuda()


@torch.inference_mode()
def generate(args):
    report("preprocessing", .02)
    pixels = prepare(args.image, args.remove_bg)
    report("preprocessing", .06)
    # Transformers handles the v4 -> v5 DINO attention parameter names.
    weights, _ = load_checkpoint(dino_path())
    encoder = Dinov2Model.from_pretrained(
        None, config=Dinov2Config(**config("dino.json")), state_dict=weights,
        local_files_only=True, dtype=torch.float16).eval().cuda()
    del weights
    with torch.autocast("cuda", torch.float16, cache_enabled=False):
        features = encoder(pixels).last_hidden_state.float()
        cond = torch.cat([features, torch.zeros_like(features)])
    del encoder, features, pixels
    release()
    report("preprocessing", .10)
    with torch.device("meta"):
        dit = VecSetDiT(**config("dit.json"))
    load_weights(dit, MODEL_DIR / "model.safetensors", "preprocessing", .10, .30)
    report("sampling", .30)
    latents = torch.randn((1, args.latents, dit.latent_dim), device="cuda",
                          generator=torch.Generator(device="cuda").manual_seed(args.seed))
    with torch.autocast("cuda", torch.float16, cache_enabled=False):
        sequential = args.latents == 4096 or torch.cuda.mem_get_info()[0] < 1500 * 2**20
        latents = sample_velocity(
            dit, latents, cond, steps=args.steps, guidance_scale=args.guidance,
            training_timesteps=1000, sequential=sequential,
            progress=lambda f: report("sampling", .30 + .39 * f),
        )
    del dit, cond
    release()
    report("decoding", .70)
    vae = config("vae.json")
    with torch.device("meta"):
        decoder = ShapeVAEDecoder(**vae["architecture"])
    load_weights(decoder, MODEL_DIR / "model_vae_decoder.safetensors", "decoding", .70, .75)
    grid = SurfaceGrid(**vae["mesh"])
    with torch.autocast("cuda", torch.float16, cache_enabled=False):
        shape = decoder(latents / vae["latent_scale"] + vae["latent_shift"])
        field = decoder.field
        del decoder, latents
        release()
        report("decoding", .76)
        volume = grid.sample(field, shape, lambda f: report("decoding", .76 + .13 * f))
    del field, shape
    report("decoding", .89)
    mesh = grid.extract(volume)
    del volume
    release()
    report("exporting", .94)
    if args.target_faces and len(mesh.faces) > args.target_faces:
        mesh = mesh.simplify_quadric_decimation(face_count=args.target_faces)
    if mesh.is_empty or not (0 < mesh.area < float("inf")):
        raise ValueError("VecShape produced an empty mesh")
    from mesh_validation import validate_mesh
    import trimesh
    faces, validation = validate_mesh(mesh.vertices, mesh.faces)
    # Rebuild without cached normals from the pre-repair winding.
    mesh = trimesh.Trimesh(mesh.vertices, faces, process=False)
    output = Path(args.output)
    partial = output.with_suffix(".glb.partial")
    partial.write_bytes(mesh.export(file_type="glb", include_normals=True))
    info = dict(engine="vecshape", mesh_validation=validation, precision="fp16", seed=args.seed, latents=args.latents,
                guidance=args.guidance, steps=args.steps, target_faces=args.target_faces,
                remove_bg=args.remove_bg, triangles=len(mesh.faces), offload=True,
                peak_allocated_mib=torch.cuda.max_memory_allocated() // 2**20,
                peak_reserved_mib=torch.cuda.max_memory_reserved() // 2**20)
    output.with_suffix(".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    partial.replace(output)
    report("done", 1, info=info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--remove-bg", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--latents", type=int, choices=[2048, 4096], default=4096)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--guidance", type=float, default=5)
    parser.add_argument("--target-faces", type=int, default=0)
    generate(parser.parse_args())
