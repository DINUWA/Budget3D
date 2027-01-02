# Microsoft TRELLIS.2 in Budget3D Studio

The app runs TRELLIS locally inside its isolated worker process, using the
shared Python runtime for native ComfyUI model loading, sampling, CPU offloading
and mesh/texture decoding. The ComfyUI browser/node editor is not launched. No
image is sent to a remote service.

## Setup

Keep the original Hugging Face checkout at `TRELLIS.2/`. Run:

```powershell
scripts\setup_trellis.ps1
```

This reuses (or prepares) the shared runtime `backend/.venv-shared`, downloads
the missing DINO image encoder and structure decoder, and streams copies of the
existing checkpoint tensors into native loader bundles under
`third_party/ComfyUI/models`. Original weights are not changed. The initial
integration uses BF16, not INT8. Allow approximately 20 GB of additional space
for the model bundles and downloads.

Tested ComfyUI source revision: `e9afbccc2669677076feb08e52658f129cd8c12b`.
PyTorch: `2.9.1+cu128`. Shared runtime requirements, including the ComfyUI
worker dependencies, are in `backend/requirements-shared.txt`.

Checkpoint reads use safetensors 0.8+ with its `pread` backend. This avoids a
reproduced Windows native access violation in PyTorch's mmap storage slicing.
BF16 tensor values and metadata are preserved. Worker failures include their
exit code and native fault stack in the job log.
Diffusion linear layers adopt the loaded tensors rather than allocating a
second full copy while constructing the model, reducing peak host RAM use.

## Controls

Select **Microsoft TRELLIS.2** under **AI model**. Geometry resolution (512/1024),
texture size (1K/2K/4K), target triangles, steps, seed, smooth shading and CPU/RAM
offloading are independent settings. The default Detail preset uses 1024 geometry,
2K textures, 20 steps, 200,000 target triangles, smooth normals and offloading on.
Preview uses 50K/1K/12 steps; Maximum uses 500K/4K/24 steps and needs more memory.
Smooth normals are exported explicitly and averaged across coincident UV-seam
positions, avoiding flat triangle shading in Blender. Clean surface geometry is
on by default: native solid remeshing at 512 with four smoothing iterations runs
before decimation and baking. The AI still generates at the selected 512/1024
resolution. Cleanup reduces surface shards but may change very thin geometry;
it can be turned off independently. Transparent PNG/WebP is
recommended; opaque images
are accepted without automatic background removal.

Offloading uses ComfyUI's low-VRAM mode, keeps pinned memory disabled and reserves
1 GB for the desktop. Generation and Budget3D mesh exports share a GPU queue.
Actual memory demand depends on generated geometry as well as resolution.
The app reports failures without silently lowering the requested resolution.

TRELLIS results use a GLB mesh viewer and direct textured GLB download. The
Budget3D Gaussian PLY and TSDF export flow stays available for Budget3D results.
TRELLIS results and their settings are restored when the backend restarts.

## Real GPU test

```powershell
backend\.venv\Scripts\python.exe scripts\test_trellis.py
```

This uses the first view of the existing lamp fixture, seed 42, 1024 geometry,
1K texture, 12 steps and CPU/RAM offloading. It writes a JSON test report, worker
log and (on success) GLB under `outputs/`. Each successful GLB has a JSON sidecar
with elapsed time, triangle count and peak process/GPU memory. Intermediate
geometry is kept under `outputs/trellis_debug/` if texture baking later fails.

The Windows crash regression passed on 2026-11-17 using the previously failing
image: 1024 geometry / 1K textures / 12 steps / offloading, 47,084 triangles,
249.3 seconds, 7.99 GiB peak allocated VRAM and 9.0 GiB peak worker RAM. The GLB
was reopened and its finite geometry and embedded 1024×1024 texture verified.
Memory and timing vary with the input and other running applications.

The Detail preset was also verified with the same image: 1024 AI geometry,
512 surface cleanup, 20 steps, 199,980 triangles, 2K texture and smooth normals.
The run completed in 229.4 seconds with 7.89 GiB peak allocated VRAM and 9.01 GiB
peak worker RAM. Background Blender renders confirmed the faceted surface was
removed. Some generated texture/color artifacts remain.

To refresh the existing portable desktop package after a frontend build:

```powershell
cd frontend
npm run build
cd ..
scripts\update_portable_trellis.ps1
```

The update keeps `.before-trellis` backups. Keep the portable application inside
this project: its TRELLIS runtime and model files are shared from the project
root rather than bundled again into the executable folder.
