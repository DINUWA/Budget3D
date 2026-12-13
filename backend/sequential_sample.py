"""Run Idol in non-overlapping stages for low memory or non-BF16 devices."""
import argparse
import gc
import os
from pathlib import Path
import sys

import storage_paths as storage


def low_encoder_memory(torch, native, limit_mib=None):
    # Phase 4 FP32 DINO peaked at 3638 MiB. Leave headroom for the driver.
    try:
        free_bytes, _ = torch.cuda.mem_get_info()
    except (AttributeError, RuntimeError, OSError):
        # Respect an explicit test ceiling even if the driver cannot report free VRAM.
        if not limit_mib:
            return False
        free_bytes = limit_mib * 2**20
    if limit_mib:
        free_bytes = min(free_bytes, limit_mib * 2**20)
    return free_bytes < (2560 if native else 4096) * 1024**2


def configure_device(torch, hip_index, limit_mib):
    if hip_index is not None:
        if not torch.version.hip:
            raise RuntimeError("The selected Radeon runtime did not load HIP.")
        torch.cuda.set_device(hip_index)
        os.environ["ATTN_BACKEND"] = "sdpa"
    if limit_mib is not None:
        if limit_mib <= 0:
            raise ValueError("VRAM limit must be positive")
        index = torch.cuda.current_device()
        total = torch.cuda.get_device_properties(index).total_memory
        torch.cuda.set_per_process_memory_fraction(min(1.0, limit_mib * 2**20 / total), index)


def prepare_inputs(pre, path, native, torch, report, cpu_encoder=False):
    """Keep only the active image network on the GPU."""
    import numpy as np
    from PIL import Image
    from tensordict import TensorDict

    with torch.no_grad(), Image.open(path) as image:
        prepared = pre.pre(image, background_remover=pre.birefnet.half().to("cuda"),
                           image_size=1024, crop_margin=pre.margin)
        del pre.birefnet
        report("Background removal")
        device = "cpu" if cpu_encoder else "cuda"
        pixels = torch.from_numpy(np.array(prepared)).permute(2, 0, 1).float().div(255)[None].to(device)
        encoder = pre.encoder
        encoder.device = pixels.device
        if cpu_encoder or not native:
            encoder.dinov3.float()
        encoder.dinov3.to(device)
        vision = encoder._dinov3_tokens(pixels)
        del encoder.dinov3
        report("DINOv3")
        vae = encoder.flux2_vae
        if cpu_encoder or not native:
            vae.float()
            # The upstream encoder passes BF16 pixels even when the VAE is FP32.
            encode = vae.encode
            vae.encode = lambda value: encode(value.float())
        vae.to(device)
        try:
            texture = encoder._flux2_tokens(pixels)
        finally:
            if cpu_encoder or not native:
                del vae.encode
        return prepared, TensorDict({"feature1": vision, "feature2": texture}, batch_size=1).to("cuda")


def main():
    parser = argparse.ArgumentParser()
    for key in ("image", "out", "ckpt", "precision"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--mode", default="synthetic")
    parser.add_argument("--budget", type=float, default=0.4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--lora")
    parser.add_argument("--turbo", action="store_true")
    parser.add_argument("--vram-limit-mib", type=int, help="Optional PyTorch allocator ceiling for testing")
    parser.add_argument("--cpu-encoder", action="store_true")
    parser.add_argument("--hip-index", type=int)
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    import torch
    configure_device(torch, args.hip_index, args.vram_limit_mib)
    peaks = []

    def report(stage):
        torch.cuda.synchronize()
        peaks.append(torch.cuda.max_memory_allocated() / 2**20)
        print(f"{stage}: peak {peaks[-1]:.1f} MiB allocated, "
              f"{torch.cuda.max_memory_reserved() / 2**20:.1f} MiB reserved", flush=True)
        gc.collect()
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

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
    if not args.cpu_encoder and low_encoder_memory(torch, native, args.vram_limit_mib):
        print("GPU headroom low, switching image encoders to CPU", flush=True)
        args.cpu_encoder = True
    prepared, cond = prepare_inputs(pre, args.image, native, torch, report, args.cpu_encoder)
    del pre
    report("VAE")

    model, _ = load.load_budget3d(args.ckpt, turbo=args.turbo, lora=args.lora,
                                  device="cuda", weights_dir=base)
    for layer in model.modules():
        if hasattr(layer, "bf16_blocks"):
            layer.bf16_blocks = native
    del layer
    print("Sampling", flush=True)
    sampler = sample_turbo if args.turbo else sample
    latent, camera, layout = sampler(model, cond, budget=args.budget, seed=args.seed, device="cuda")
    if not torch.isfinite(latent).all().item():
        raise ValueError("Non-finite latent in compatibility mode")
    layout = str(layout)
    del model, cond, camera
    report("Sampling")
    print("Decoding", layout)
    dec, gs, cfg = load.load_decoders(base, "cuda")
    load.decode_gaussians(latent, dec, gs, cfg).save_ply(args.out)
    del latent, dec, gs, cfg
    prepared.save(str(Path(args.out).with_suffix("")) + "_input.png")
    prepared.close()
    report("Decoding")
    print("Peak allocated MiB", max(peaks))


if __name__ == "__main__":
    main()
