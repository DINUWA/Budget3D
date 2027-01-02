# VecShape in Budget3D Studio

Select **3D Mesh Gen → VecShape** and use one reference view. Transparent
images keep their alpha mask. For opaque inputs, enable BiRefNet or use an
already isolated subject. Start with Balanced (4096 latents, 30 steps).
The output is a geometry-only GLB. Choose Original mesh for full detail,
or set a triangle target to simplify before export.

## Local setup

The engine uses the shared Python runtime (`backend/.venv-shared`) and CUDA GPU
queue. On a fresh development checkout run `scripts/setup.ps1 -RuntimeOnly`,
then `scripts/setup_trellis.ps1 -RuntimeOnly`.
The geometry libraries live in `.runtime-cache/vecshape-deps`. No model
download runs during inference.

The default development model folder is `models/VecShape`. The standalone
build uses the same subfolder under the selected model directory.

| Local file | Source |
|---|---|
| model.safetensors | wushuang98/VecShape, dit/model.safetensors |
| model_vae_decoder.safetensors | wushuang98/VecShape, vae_decoder/model.safetensors |
| dinov2-large.safetensors | facebook/dinov2-large, model.safetensors |

The loader also recognizes DINOv2 Large in the shared mesh clip_vision
folder. Development builds can reuse the external ComfyUI copy specified
by `BUDGET3D_ULTRATEX_COMFY`. The offline package includes a local encoder.
BiRefNet comes from the existing background removal entry in Model Management.

## Memory and diagnostics

DINO, the diffusion transformer and the decoder run sequentially. The
worker reuses a 144 MiB DiT buffer and a 36 MiB decoder buffer and stores linear layers in
FP16. All presets use 4096 latents and split the two guidance passes. The
experimental 2048 setting also splits them if CUDA reports less than 1500 MiB free after loading the DiT.
Reading weights on every job can take several minutes on a slow disk.

Each output has a JSON file with the seed, generation settings, triangle
count and peak PyTorch GPU allocations in MiB. These numbers exclude other
processes and driver overhead. See the matching log for worker errors.

Source revisions and attribution are in `backend/vecshape_core/__init__.py`,
`LICENSE` and `NOTICE` in the same directory.

