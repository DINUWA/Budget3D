"""Run Idol in non-overlapping stages for low memory or non-BF16 devices."""
import argparse
import gc
import os
from pathlib import Path
import sys

import storage_paths as storage


def main():
    parser = argparse.ArgumentParser()
    for key in ("image", "out", "ckpt", "precision"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--mode", default="synthetic")
    parser.add_argument("--budget", type=float, default=0.4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--lora")
    parser.add_argument("--turbo", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    import torch
    weights = storage.IDOL
    managed = (weights / "idol/config.json").is_file()
    if managed:
        os.environ["BUDGET3D_FLUX2_VAE"] = str(weights / "flux")
        os.environ["BUDGET3D_DINOV3"] = str(weights / "dinov3/vith16plus_lvd1689m")
    from budget3d.models import load
    from budget3d.sampling.sampler import ImagePreprocessor, sample
    from budget3d.sampling.turbo import sample_turbo

    base = str(weights / "idol") if managed else load.idol_weights_dir()
    native = args.precision == "bf16"
    print("Preprocessing", args.precision)
    pre = ImagePreprocessor(base, "cpu", args.mode)
    pre.dev = "cuda"
    pre.birefnet = pre.birefnet.half().to("cuda")
    encoder = pre.encoder
    encoder.device = torch.device("cuda")
    if not native:
        encoder.dinov3.float()
        vae = encoder.flux2_vae.float()
        # The upstream encoder feeds BF16 pixels. Match the FP32 VAE at its boundary.
        encode = vae.encode
        vae.encode = lambda pixels: encode(pixels.float())
    encoder.dinov3.to("cuda")
    encoder.flux2_vae.to("cuda")
    prepared, cond = pre(args.image)
    if not native:
        del vae.encode
        del encode, vae
    del encoder, pre
    gc.collect()
    torch.cuda.empty_cache()

    model, _ = load.load_budget3d(args.ckpt, turbo=args.turbo, lora=args.lora,
                                  device="cuda", weights_dir=base)
    for layer in model.modules():
        if hasattr(layer, "bf16_blocks"):
            layer.bf16_blocks = native
    print("Sampling", flush=True)
    sampler = sample_turbo if args.turbo else sample
    latent, _, layout = sampler(model, cond, budget=args.budget, seed=args.seed, device="cuda")
    if not torch.isfinite(latent).all().item():
        raise ValueError("Non-finite latent in compatibility mode")
    del model, cond
    gc.collect()
    torch.cuda.empty_cache()
    print("Decoding", layout)
    dec, gs, cfg = load.load_decoders(base, "cuda")
    load.decode_gaussians(latent, dec, gs, cfg).save_ply(args.out)
    prepared.save(str(Path(args.out).with_suffix("")) + "_input.png")
    print("Peak allocated MiB", torch.cuda.max_memory_allocated() // 2**20)


if __name__ == "__main__":
    main()
