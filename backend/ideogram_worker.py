"""Isolated, low-VRAM Ideogram 4.6 inference with ComfyUI's native nodes."""
import argparse
import gc
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("BUDGET3D_TRELLIS_ROOT", Path(__file__).resolve().parents[1]))
COMFY = ROOT / "third_party/ComfyUI-Ideogram"


def report(stage, progress):
    print("IDEOGRAM_EVENT " + json.dumps({"status": stage, "progress": progress}), flush=True)


def boot(reserve_vram):
    sys.path[:0] = [str(COMFY), str(COMFY / ".python-deps")]
    sys.argv = [str(COMFY / "main.py"), "--lowvram", "--disable-dynamic-vram",
                "--disable-pinned-memory", "--reserve-vram", reserve_vram,
                "--use-pytorch-cross-attention", "--disable-comfy-compiler"]
    import comfy.options
    comfy.options.enable_args_parsing()


def run(request):
    import numpy as np
    import torch
    from PIL import Image, ImageOps

    import comfy.model_management as mm
    import comfy.samplers
    import comfy.sd
    import comfy.storage
    import comfy.utils
    from comfy_extras.nodes_custom_sampler import BasicGuider, Noise_RandomNoise, SamplerCustomAdvanced
    from comfy_extras.nodes_edit_model import ReferenceMultiLatent
    from comfy_extras.nodes_flux import EmptyFlux2LatentImage
    from comfy_extras.nodes_ideogram4 import Ideogram46MagicPrompt, ideogram4_sigmas
    from trellis_worker import load_checkpoint

    if request is None:
        if not torch.cuda.is_available():
            raise RuntimeError("Ideogram requires a CUDA-enabled PyTorch runtime.")
        print(f"Ideogram CUDA runtime ready on {torch.cuda.get_device_name(0)}")
        return

    def release():
        mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()

    def read_weights(path):
        # The mesh workers use pread to avoid Windows mmap faults and slow page-in
        # while PyTorch moves checkpoint tensors from disk-backed storage to CUDA.
        state, metadata = load_checkpoint(path)
        comfy.storage.annotate_state_dict(state, path)
        return state, metadata

    def load_vae():
        state, metadata = read_weights(request["weights"]["vae"])
        vae = comfy.sd.VAE(sd=state, metadata=metadata)
        vae.throw_exception_if_invalid()
        return vae

    weights = request["weights"]
    prompt, seed = request["prompt"], request["seed"]
    width, height = request["width"], request["height"]
    reference = None
    if request.get("_image_path"):
        with Image.open(request["_image_path"]) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        scale = min(1.0, request["max_side"] / max(image.size))
        width, height = (max(32, round(side * scale / 32) * 32) for side in image.size)
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        reference = torch.from_numpy(np.array(image)).float().div_(255).unsqueeze(0)

    report("preprocessing", 0.05)
    with torch.inference_mode():
        # ComfyUI's default LOW_VRAM policy puts CLIP entirely on the CPU.
        # Keep CPU storage and let the patcher move layers to CUDA as needed.
        encoder, metadata = read_weights(weights["encoder"])
        encoder, metadata = comfy.utils.convert_old_quants(encoder, model_prefix="", metadata=metadata)
        clip = comfy.sd.load_text_encoder_state_dicts(
            [encoder], clip_type=comfy.sd.CLIPType.IDEOGRAM4,
            tokenizer_data={key: value for key, value in (metadata or {}).items() if key.endswith("_tokenizer_json")},
            model_options={"load_device": mm.get_torch_device(), "initial_device": torch.device("cpu")},
        )
        del encoder, metadata
        if request["magic_prompt"]:
            lora, _ = load_checkpoint(weights["lora"])
            _, magic_clip = comfy.sd.load_lora_for_models(None, clip, lora, 0, 1)
            del lora
            prompt = Ideogram46MagicPrompt.execute(
                magic_clip, prompt, seed, width=width, height=height,
                images={"image1": reference} if reference is not None else None,
            ).result[0]
            del magic_clip
            release()

        positive = clip.encode_from_tokens_scheduled(clip.tokenize(prompt))
        del clip
        release()

        if reference is None:
            latent = EmptyFlux2LatentImage.execute(width, height).result[0]
        else:
            vae = load_vae()
            positive, _, latent = ReferenceMultiLatent.execute(
                positive, {"resolution": "keep resolution"}, vae=vae, images={"image1": reference}
            ).result
            del vae, reference
            release()

        report("sampling", 0.35)
        diffusion, metadata = read_weights(weights["diffusion"])
        model = comfy.sd.load_diffusion_model_state_dict(diffusion, metadata=metadata)
        del diffusion, metadata
        if model is None:
            raise RuntimeError("The Ideogram diffusion checkpoint could not be loaded.")
        guider = BasicGuider.execute(model, positive).result[0]
        steps = request["steps"]
        sigmas = ideogram4_sigmas(steps, width, height, 1.25, 2.25, 0.25)
        comfy.utils.set_progress_bar_global_hook(
            lambda step, total, *_args, **_kwargs: report("sampling", 0.4 + 0.45 * step / max(total, 1)),
        )
        samples = SamplerCustomAdvanced.execute(
            Noise_RandomNoise(seed), guider, comfy.samplers.sampler_object("euler"), sigmas, latent,
        ).result[0]["samples"]
        comfy.utils.set_progress_bar_global_hook(None)
        del guider, model, positive, latent
        release()

        report("decoding", 0.9)
        vae = load_vae()
        pixels = vae.decode(samples)[0].float().cpu().mul(255).round().clamp(0, 255).to(torch.uint8)
        Image.fromarray(pixels.numpy()).save(request["output"], format="PNG")
        del vae
        release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="?", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check and args.request is None:
        parser.error("Provide a request file or --check.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    request = None if args.check else json.loads(args.request.read_text(encoding="utf-8-sig"))
    # Reference latents and autoregressive prompt expansion need room for activations.
    extra_headroom = request and (request.get("_image_path") or request["magic_prompt"])
    boot(reserve_vram="2.0" if extra_headroom else "1.0")
    run(request)
