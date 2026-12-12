"""Repackage the user's original TRELLIS weights for native ComfyUI loaders.

Tensor bytes are streamed unchanged; original checkpoints are never modified.
Only the missing structure decoder and DINO image encoder are downloaded.
"""
import argparse
import json
import shutil
import struct
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "third_party/ComfyUI/models"


def download(url, destination):
    if destination.exists():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {destination.name}", flush=True)
    request = urllib.request.Request(url + "?download=true&size=" + str(time.time_ns()), headers={"Range": "bytes=0-0"})
    with urllib.request.urlopen(request, timeout=40) as source:
        total = int(source.headers["Content-Range"].split("/")[1])
    temporary = destination.with_suffix(".download")
    with temporary.open("wb") as target:
        target.truncate(total)
    chunk_size = 4 * 1024 * 1024
    def fetch(start):
        end = min(total, start + chunk_size) - 1
        for attempt in range(3):
            try:
                request = urllib.request.Request(url + f"?download=true&part={start}&attempt={attempt}",
                                                 headers={"Range": f"bytes={start}-{end}"})
                with urllib.request.urlopen(request, timeout=40) as source:
                    data = source.read(end - start + 2)
                if len(data) != end - start + 1:
                    raise ValueError("Unexpected download range size")
                with temporary.open("r+b") as target:
                    target.seek(start)
                    target.write(data)
                return len(data)
            except Exception:
                if attempt == 2:
                    raise
        return 0
    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in as_completed([pool.submit(fetch, start) for start in range(0, total, chunk_size)]):
            done += result.result()
            if done % (64 * 1024 * 1024) == 0 or done == total:
                print(f"{destination.name}: {done // 2**20}/{total // 2**20} MiB", flush=True)
    temporary.replace(destination)


def repack(sources, destination, metadata=None):
    if destination.exists():
        return
    header = {}
    offset = 0
    inputs = []
    for path, prefix in sources:
        with path.open("rb") as source:
            size = struct.unpack("<Q", source.read(8))[0]
            original = json.loads(source.read(size))
        data_size = max(v["data_offsets"][1] for k, v in original.items() if k != "__metadata__")
        for name, value in original.items():
            if name == "__metadata__":
                continue
            value = dict(value)
            value["data_offsets"] = [n + offset for n in value["data_offsets"]]
            header[prefix + name] = value
        inputs.append((path, size + 8, data_size))
        offset += data_size
    header["__metadata__"] = {"source": "microsoft/TRELLIS.2-4B", **(metadata or {})}
    encoded = json.dumps(header, separators=(",", ":")).encode()
    encoded += b" " * (-len(encoded) % 8)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".partial")
    print(f"Repacking {destination.name} ({offset / 2**30:.2f} GiB)", flush=True)
    with temporary.open("wb") as target:
        target.write(struct.pack("<Q", len(encoded)))
        target.write(encoded)
        for path, start, remaining in inputs:
            with path.open("rb") as source:
                source.seek(start)
                while remaining:
                    chunk = source.read(min(4 * 1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError(f"Truncated checkpoint: {path}")
                    target.write(chunk)
                    remaining -= len(chunk)
    temporary.replace(destination)


def prepare():
    ckpts = ROOT / "TRELLIS.2/ckpts"
    structure = ROOT / ".runtime-cache/trellis/ss_dec_conv3d_16l8_fp16.safetensors"
    download("https://huggingface.co/microsoft/TRELLIS-image-large/resolve/main/ckpts/ss_dec_conv3d_16l8_fp16.safetensors", structure)
    download("https://huggingface.co/Comfy-Org/Pixal3D/resolve/main/clip_vision/dino_v3_L_naf_fp32.safetensors",
             MODELS / "clip_vision/dino_v3_L_naf_fp32.safetensors")
    def ck(name):
        return ckpts / (name + ".safetensors")
    repack([
        (ck("ss_flow_img_dit_1_3B_64_bf16"), "structure_model."),
        (ck("slat_flow_img2shape_dit_1_3B_512_bf16"), "img2shape_512."),
        (ck("slat_flow_img2shape_dit_1_3B_1024_bf16"), "img2shape."),
    ], MODELS / "diffusion_models/budget3d_trellis_shape_bf16.safetensors")
    for resolution in (512, 1024):
        repack([(ck(f"slat_flow_imgshape2tex_dit_1_3B_{resolution}_bf16"), "shape2txt.")],
               MODELS / f"diffusion_models/budget3d_trellis_texture_{resolution}_bf16.safetensors",
               {"is_512": "true"} if resolution == 512 else None)
    repack([(structure, "struct_dec."), (ck("shape_dec_next_dc_f16c32_fp16"), "shape_dec.")],
           MODELS / "vae/budget3d_trellis_shape_vae.safetensors")
    repack([(ck("tex_dec_next_dc_f16c32_fp16"), "txt_dec.")],
           MODELS / "vae/budget3d_trellis_texture_vae.safetensors")
    print("TRELLIS local weights ready.", flush=True)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    prepare()
