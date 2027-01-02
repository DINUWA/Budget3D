"""Run UltraTex's modular GGUF nodes in an isolated local ComfyUI process."""
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps
from websockets.sync.client import connect

import pipeline
import storage_paths as storage
from worker_process import start_worker

_default = (storage.RUNTIME / "utx/ComfyUI" if (storage.RUNTIME / "standalone.flag").is_file()
            else Path("E:/ComfyUI-Easy-Install/ComfyUI-Easy-Install/ComfyUI"))
COMFY = Path(os.getenv("BUDGET3D_ULTRATEX_COMFY", _default))
MODELS = storage.MODELS / "ultratex" if storage.MODELS and "BUDGET3D_ULTRATEX_COMFY" not in os.environ else COMFY / "models"
PYTHON = Path(os.getenv("BUDGET3D_ULTRATEX_PYTHON", str(COMFY.parent / "python_embeded/python.exe")))
NODES = ["ComfyUI-GGUF", "comfyui_ultratex_modular"]
UNET = "flux-2-klein-base-9b-Q4_0.gguf"
CLIP = "Qwen3-8B-Q4_K_M.gguf"
VAE = "flux2-vae.safetensors"
BG = "birefnet.safetensors"
DECODER = "ultratex_flux2_decoder.pt"
LORAS = {"albedo": "ultratex_flux2.safetensors", "mr": "ultratex_flux2_mr.safetensors"}


def status():
    files = [PYTHON, COMFY / "main.py", *(COMFY / "custom_nodes" / n / "__init__.py" for n in NODES)]
    models = MODELS
    files.extend([models / "diffusion_models" / UNET, models / "text_encoders" / CLIP,
                  models / "vae" / VAE, models / "background_removal" / BG,
                  models / "ultratex" / DECODER, *(models / "loras" / n for n in LORAS.values())])
    missing = [str(p) for p in files if not p.is_file()]
    return {"ready": not missing, "missing": missing}


def graph(image, texture_size, steps, seed, resolution=1024, views=6):
    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}

    def generate(task):
        return node("UTXGenerateTextureViewsV23", model=["model", 0],
                    vae=["vae", 0], positive=["positive", 0], negative=["negative", 0], source=["prepare", 0],
                    lora_name=LORAS[task], lora_strength=1., decoder_name=DECODER, task=task,
                    view_resolution=resolution, view_count=views if task == "albedo" else 6,
                    seed=seed, steps=steps, guidance=4., denoise=1., sparse_retention=.2,
                    extra_angle_mode="guided" if task == "albedo" else "independent",
                    extra_denoise=.55, extra_steps=steps, tiled_decode=True)

    return {
        "file": node("Load3DAdvanced", model_file="3d/input.glb", viewport_state="", width=512, height=512),
        "mesh": node("UTXFileToMesh", file=["file", 0]),
        "uv": node("UTXUnwrapMeshUVV25", mesh=["mesh", 0], atlas_size=4096, uv_mode="comfy_gpu", padding=16),
        "image": node("LoadImage", image=image),
        "bg": node("LoadBackgroundRemovalModel", bg_removal_name=BG),
        "mask": node("RemoveBackground", bg_removal_model=["bg", 0], image=["image", 0]),
        "prepare": node("UTXPrepareTextureV25", mesh=["uv", 0], reference=["image", 0],
                        mask=["mask", 0], alignment="front", mask_polarity="foreground",
                        normal_mode="auto_smooth", normal_view_resolution=resolution,
                        camera_fit="custom", image_margin_percent=0, image_padding_pixels=0, reference_zoom=1.),
        "model": node("UnetLoaderGGUF", unet_name=UNET),
        "clip": node("CLIPLoaderGGUF", clip_name=CLIP, type="flux2"),
        "vae": node("VAELoader", vae_name=VAE),
        "positive": node("UTXTextEncode", clip=["clip", 0], text=""),
        "negative": node("UTXTextEncode", clip=["clip", 0], text=""),
        "color": generate("albedo"),
        "material": generate("mr"),
        "bake": node("UTXFastSurfaceTextureBaker", albedo_setup=["color", 3], albedo_views=["color", 0],
                     mr_setup=["material", 3], mr_views=["material", 0], texture_size=texture_size,
                     completion="surface_fill", upscale_mode="fast_detail", device="auto"),
        "save": node("SaveGLB", mesh=["bake", 0], filename_prefix="textured"),
    }


def _execute(job, work, reference):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(path, data=None):
        body = json.dumps(data).encode() if data else None
        req = urllib.request.Request(url + path, body, {"Content-Type": "application/json"})
        try:
            with client.open(req, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as err:
            raise RuntimeError(err.read().decode(errors="replace")[:800]) from err

    (work / "user").mkdir()
    cmd = [str(PYTHON), "-s", "main.py", "--listen", "127.0.0.1", "--port", str(port),
           "--disable-cuda-malloc", "--disable-dynamic-vram", "--reserve-vram", "3",
           "--disable-auto-launch", "--disable-all-custom-nodes", "--whitelist-custom-nodes", *NODES]
    if MODELS != COMFY / "models":
        cmd += ["--models-directory", str(MODELS)]
    for folder in ("user", "input", "output", "temp"):
        cmd += [f"--{folder}-directory", str(work / folder)]
    with (work / "worker.log").open("wb") as log:
        proc = start_worker(cmd, cwd=COMFY, stdout=log, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        job._proc = proc
        try:
            deadline = time.monotonic() + 180
            while not job._cancel.wait(.5):
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("UltraTex could not start ComfyUI.")
                try:
                    request("/system_stats")
                    break
                except urllib.error.URLError:
                    continue
            if job._cancel.is_set():
                raise RuntimeError("Cancelled")
            settings = job.params
            prompt = graph("front.png", settings["texture_size"], settings["steps"], settings["seed"])
            # Preserve a supplied cutout instead of inferring the silhouette again.
            with Image.open(reference) as image:
                front = ImageOps.exif_transpose(image).convert("RGBA")
                front.save(reference.parent / "front.png")
                if front.getchannel("A").getextrema() == (0, 255):
                    prompt["prepare"]["inputs"].update(mask=["image", 1], mask_polarity="background")
                    del prompt["bg"], prompt["mask"]
            with connect(f"ws://127.0.0.1:{port}/ws?clientId={job.job_id}", proxy=None,
                         close_timeout=1) as events:
                prompt_id = request("/prompt", {"prompt": prompt, "client_id": job.job_id})["prompt_id"]
                job.status, job.progress = "sampling", .10
                deadline = time.monotonic() + 7200
                completed = set()
                while not job._cancel.is_set():
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("UltraTex stopped or exceeded two hours.")
                    try:
                        message = events.recv(timeout=2)
                    except TimeoutError:
                        message = None
                    if isinstance(message, bytes):
                        continue
                    if message:
                        event = json.loads(message)
                        data = event.get("data", {})
                        if event["type"] == "executing" and data.get("node"):
                            completed.add(data["node"])
                            print(f"[UltraTex {job.job_id}] {data.get('node')}", flush=True)
                            job.progress = .1 + .82 * len(completed) / len(prompt)
                            if data["node"] in ("bake", "save"):
                                job.status = "decoding"
                        if event["type"] not in ("execution_success", "execution_error", "execution_interrupted"):
                            continue
                    result = request("/history/" + prompt_id).get(prompt_id)
                    if not result:
                        continue
                    status_info = result["status"]
                    if status_info["status_str"] != "success":
                        for event, details in status_info["messages"]:
                            if event == "execution_error":
                                raise RuntimeError(f'{details.get("node_type")}: {details.get("exception_message")}')
                        raise RuntimeError("UltraTex generation interrupted.")
                    job.status, job.progress = "decoding", .95
                    return next((work / "output").glob("textured*.glb"))
                raise RuntimeError("Cancelled")
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            job._proc = None


def _run(job, work, reference):
    acquired = False
    try:
        while not job._cancel.is_set():
            acquired = pipeline.GPU_LOCK.acquire(timeout=.25)
            if acquired:
                break
        if job._cancel.is_set():
            return
        job.status, job.progress = "preprocessing", .04
        staged = _execute(job, work, reference)
        output_dir = Path(job.params.get("_output_dir", storage.OUTPUTS))
        uploads_dir = Path(job.params.get("_uploads_dir", storage.UPLOADS))
        output_dir.mkdir(parents=True, exist_ok=True)
        uploads_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / f"{job.job_id}.glb"
        with job._publish:
            if job._cancel.is_set():
                return
            shutil.move(reference, uploads_dir / reference.name)
            meta = {k: v for k, v in job.params.items() if not k.startswith("_")}
            output.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
            staged.replace(output)
            job.output_path = output
            job.status, job.progress = "done", 1.
    except Exception as exc:
        job.error = str(exc) or "UltraTex did not produce a GLB."
        log = work / "worker.log"
        if log.exists() and not job._cancel.is_set():
            print(log.read_text(encoding="utf-8", errors="replace")[-12000:])
        job.status = "error"
    finally:
        if job._cancel.is_set():
            job.status = "cancelled"
        if acquired:
            pipeline.GPU_LOCK.release()
        shutil.rmtree(work, ignore_errors=True)


def start_job(job, work, reference):
    threading.Thread(target=_run, args=(job, work, reference), daemon=True).start()

