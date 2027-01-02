<div align="center">
  <img src="docs/assets/icon.png" alt="Budget3D Studio Logo" width="128" height="128" />

  <h1>Budget3D Studio</h1>

  <p><strong>An all-in-one local AI 3D creation studio for Windows.</strong><br />
  Generate concepts, 3D meshes, Gaussian splats, high-relief refinements, and PBR textures — offline on your own GPU.</p>

  <p>
    <img src="https://img.shields.io/badge/version-1.0.0-7c3aed?style=flat-square" alt="Version 1.0.0" />
    <img src="https://img.shields.io/badge/platform-Windows%2011%20x64-0ea5e9?style=flat-square" alt="Windows 11 x64" />
    <img src="https://img.shields.io/badge/compute-Local%20CUDA%20GPU-16a34a?style=flat-square" alt="Local CUDA GPU" />
    <img src="https://img.shields.io/badge/stack-Electron%20%C2%B7%20React%20%C2%B7%20Three.js%20%C2%B7%20PyTorch-4f46e5?style=flat-square" alt="Tech Stack" />
    <img src="https://img.shields.io/badge/license-MIT-64748b?style=flat-square" alt="MIT License" />
  </p>

  <p>
    <a href="#features">Features</a> ·
    <a href="#whats-new-in-v100">What's New</a> ·
    <a href="#offline-installation-windows-x64-v100">Offline Setup</a> ·
    <a href="#development-setup">Development</a> ·
    <a href="#documentation">Docs</a>
  </p>
</div>

<p align="center">
  <img src="docs/assets/studio-preview.jpg" alt="Budget3D Studio desktop workspace displaying a textured GLB model, engine controls, and the Asset Library" width="100%" />
  <br />
  <sub>Budget3D Studio v1.0.0 — Mesh Model workspace with interactive 3D viewport, UltraTex PBR-textured GLB preview, Direct3D-V3 refinement action, and unified Asset Library.</sub>
</p>

---

## Overview

**Budget3D Studio** brings modern local 3D generation workflows into a single Windows desktop application powered by **Electron**, **React**, **Three.js**, and **PyTorch**. No images or meshes are uploaded to external cloud services — every model runs locally inside a managed GPU queue with hardware-aware presets, background isolation, diagnostics, and an integrated asset library.

---

## Features

### Unified Creation Workflows

| Workspace | Engine(s) | Output | Highlights |
| --- | --- | --- | --- |
| **Image Gen** | Ideogram 4.6 Dev (`INT8 ConvRot`) | PNG | Local text/image generation with optional Magic Prompt LoRA and **Generate Grey Clay from Color** for downstream refinement. |
| **Mesh Model** | **TRELLIS.2** (BF16) | Textured `.glb` | Geometry & PBR textures with Preview / Detail / Maximum / Custom presets, smooth normals, solid remeshing cleanup, and CPU/RAM offloading. |
| **Mesh Model** | **Pixal3D** & **4-View** (`INT8 ConvRot`) | `.glb` | Single-view Y-up mesh generation and 4-view (Front / Left / Back / Right) reconstruction. |
| **Mesh Model** | **VecShape** (FP16) | Untextured `.glb` | Fast single-image geometry engine sharing the TRELLIS runtime with low-VRAM split guidance passes and per-job diagnostics. |
| **3DGS Model** | Budget3D-Idol / Idol-Turbo | `.ply`, `.glb`, `.zip` | Interactive Gaussian splat preview plus textured mesh export via Multi-View Rendering, TSDF Fusion, and Photometric UV Baking. |
| **3D Mesh Refine** | Direct3D-V3 (`INT8` / Lossless) | Refined `.glb` | High-detail mesh refinement with Fast 1024, Balanced 1536, and Max Detail 1536 Cascade presets. |
| **Texture** | UltraTex (GGUF, 6-view) | PBR-textured `.glb` | Generates and bakes base color, roughness, and metallic maps onto any input GLB from a front reference image. |

### Quality Presets

#### 3DGS Model — Budget3D-Idol
GPU VRAM is automatically detected to recommend a suitable preset:

| Preset | Model | Sampling | Token Budget | Typical VRAM |
| --- | --- | --- | --- | --- |
| **Low** | Idol-Turbo | 5 steps | 40% | ~6.6 GB |
| **Medium** | Idol | 50 steps | 50% | ~8.2 GB |
| **High** | Idol | 50 steps | 100% | ~9.9 GB |
| **Custom** | Configurable | Custom | 6.25% – 100% | Variable |

#### Mesh Model — TRELLIS.2
| Preset | Geometry Resolution | Texture Size | Target Triangles | Steps |
| --- | --- | --- | --- | --- |
| **Preview** | 1024 | 1K | 50,000 | 12 |
| **Detail** | 1024 | 2K | 200,000 | 20 |
| **Maximum** | 1024 | 4K | 500,000 | 24 |
| **Custom** | 512 / 1024 | 1K / 2K / 4K | Custom | Custom |

#### Mesh Model — VecShape
- **Fast** (4096 latents · 20 steps), **Balanced** (4096 latents · 30 steps), and **High** (4096 latents · 50 steps)
- Outputs a geometry-only GLB with **Original mesh** detail or custom triangle-count simplification.

#### 3D Mesh Refine — Direct3D-V3
- **Fast 1024** (`single_stage`, 8 steps, Fast INT8)
- **Balanced 1536** (`single_stage`, 8 steps, Lossless)
- **Max Detail** (`cascade`, 16 steps, Lossless)

### Additional Capabilities
- **Asset Library** — Browse, filter (`All`, `Mesh`, `3DGS`, `Images`), inspect, favorite, refine, and export generated assets directly from the studio sidebar.
- **Mesh Export Pipeline** — Export Gaussian splats as `.ply`, textured `.glb`, or `OBJ + MTL + PNG (.zip)` with Draft / Standard / High quality, configurable texture resolution (1K / 2K / 4K), progress reporting, and cancellation.
- **Smart Background Removal** — Preserves alpha transparency for cutout images and uses BiRefNet automatically for opaque photos when enabled.
- **Memory-Safe Local Execution** — Shared GPU job queue, isolated worker subprocesses, CPU/RAM offloading, and explicit fault logging.
- **Persistent Results** — Generated models, exports, and job settings are preserved across backend restarts.

---

## What's New in v1.0.0

- **VecShape Engine** (`backend/vecshape_engine.py`, `backend/vecshape_core/`) — New single-image FP16 geometry-only mesh generator sharing the TRELLIS runtime. Reuses compact DiT/decoder buffers, splits guidance passes for lower VRAM usage, supports DINOv2-Large auto-discovery, and records per-job JSON diagnostics (seed, settings, triangle count, peak PyTorch GPU allocations). See [`docs/VECSHAPE.md`](docs/VECSHAPE.md).
- **UltraTex PBR Texturing** (`backend/ultratex.py`) — New **Texture** workspace powered by an isolated per-job ComfyUI GGUF worker (`ComfyUI-GGUF` + `comfyui_ultratex_modular`). Generates 6-view albedo, roughness, and metallic textures from a single front reference and bakes them into a downloadable GLB.
- **Pre-Processing Mesh Validation** (`backend/mesh_validation.py`) — Validates indexed triangles, manifold edge adjacency, winding orientation, and enclosing cavity parity before UV unwrapping or normal generation.
- **Offline Windows x64 Installer Pipeline** (`scripts/package_bin.ps1`, `scripts/package_models.py`, `scripts/offline.nsi`, `scripts/verify_models.py`) — Split `studio.bin` + `model.bin` installer with SHA-256 verification, modular app-only vs. full-model installation, safe repair, and persistent user outputs.
- **Refreshed Studio UI** — Expanded left navigation rail covering all five creation tabs, updated preset controls, improved mesh viewer and viewport actions, and streamlined direct refinement (`Refine Mesh (Direct3D-V3)`) from generated assets.

---

## Offline Installation (Windows x64 v1.0.0)

Place all three release files in the same folder and launch **`Budget3D Studio Setup.exe`**:

1. `Budget3D Studio Setup.exe`
2. `studio.bin` *(required)*
3. `model.bin` *(optional — required for offline model installation)*

**Requirements & Behavior**
- Choose a short install path on a drive with at least **110 GiB of free space** when installing with models.
- The installer verifies **SHA-256 checksums** and installs both the application and bundled models completely offline — no manual extraction needed.
- You can install **app-only** without `model.bin` and add the models later by placing all three files together and re-running Setup.
- **Repair** overwrites packaged model files with matching names; **Uninstall** preserves your models and generated outputs.
- Models are installed under `resources/studio/models`. If you previously selected a custom model directory, switch back to **Default** in **Settings** and restart the app.
- Up-to-date **NVIDIA/GPU drivers** are required separately.

### Building the Offline Release

Prerequisites: original `releases/phase2/Studio.7z` and `files.txt`, local model weights, portable Hugging Face cache, Ideogram runtime, UltraTex ComfyUI (with `python_embeded`), backend virtual environment, and NSIS. See `scripts/package_models.py` for the full packaged model list.

```powershell
# Optional: override the default UltraTex ComfyUI path
$env:BUDGET3D_ULTRATEX_COMFY = "D:\path\to\ComfyUI"

cd frontend
npm run dist
```

Release artifacts are written to `releases/v1.0.0/` without overwriting existing releases.

---

## Development Setup

### 1. Base Setup (One-time)

See [`docs/SETUP_WINDOWS11.md`](docs/SETUP_WINDOWS11.md) for full prerequisites.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

All built-in engines (Budget3D Idol, TRELLIS.2, Pixal3D, VecShape, Ideogram,
Mesh Export and the API) share one Python environment at
`backend/.venv-shared`, defined by `backend/requirements-shared.txt`.
Set `BUDGET3D_RUNTIME_PYTHON` to override the interpreter if needed.

### 2. Run Backend & Desktop App

```powershell
# Terminal A — Start FastAPI backend
backend\run_dev.bat

# Terminal B — Start Vite + Electron desktop app
cd frontend
npm install
npm run dev
```

### Optional Engine Setup

#### Microsoft TRELLIS.2 & VecShape
```powershell
scripts\setup_trellis.ps1
# Or, on a fresh checkout when sharing only the runtime for VecShape:
scripts\setup_trellis.ps1 -RuntimeOnly
```
VecShape weights are stored under `models/VecShape` (details in [`docs/VECSHAPE.md`](docs/VECSHAPE.md)).

#### Local Image Gen (Ideogram 4.6 Dev)
Place [Ideogram 4.6 Dev](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy) weights under `models/ideogram`, prepare the CUDA runtime, and run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_ideogram.ps1
```

Generated images are saved directly to the Asset Library and can feed straight into **3D Mesh Refine → Generate Grey Clay from Color**.

#### Texture Generation (UltraTex)
Open **Texture**, drop a **GLB** mesh and a **front reference image** (PNG, JPEG, or WebP), then click **Generate Texture**. Recommended starting point: **2048 px**, **4 steps**.

- By default, development builds use `E:/ComfyUI-Easy-Install/ComfyUI-Easy-Install/ComfyUI` (or the bundled `utx/ComfyUI` in standalone builds).
- Override paths before starting Studio if your installation lives elsewhere:

```powershell
$env:BUDGET3D_ULTRATEX_COMFY  = "D:\path\to\ComfyUI"
$env:BUDGET3D_ULTRATEX_PYTHON = "D:\path\to\python_embeded\python.exe"
```

Required custom nodes: `ComfyUI-GGUF` and `comfyui_ultratex_modular`, plus CUDA and the local model files listed in `backend/ultratex.py` (no weights are downloaded during inference).

#### 3D Mesh Refine (Direct3D-V3)
Set `BUDGET3D_DIRECT3D_DIR` if your `ComfyUI-Direct3D-V3` wrapper is located outside `third_party/ComfyUI-Direct3D-V3`.

### Running Tests

```powershell
backend\.venv-shared\Scripts\python.exe -m unittest discover -s backend\tests -v
```

---

## Architecture

```text
Budget3D/
├── frontend/                  # Electron 33, React 18, Vite 6, Three.js, GaussianSplats3D
│   └── src/components/        # LeftNavRail, CategorySettingsPanel, StudioViewport, AssetLibrary, ...
├── backend/                   # FastAPI server, GPU queue & isolated worker runners
│   ├── app.py                 # API routes & job orchestration
│   ├── pipeline.py            # Budget3D-Idol 3DGS inference & shared GPU lock
│   ├── trellis.py             # TRELLIS.2 / Pixal3D worker integration
│   ├── vecshape_engine.py     # VecShape engine + vecshape_core/ implementation
│   ├── ultratex.py            # Isolated ComfyUI GGUF worker for UltraTex PBR baking
│   ├── direct3d.py            # Direct3D-V3 mesh refiner runner
│   ├── ideogram.py            # Ideogram 4.6 Dev local image generator
│   ├── mesh_export.py         # Multi-view rendering, TSDF fusion & UV baking exporter
│   └── mesh_validation.py     # Triangle adjacency, orientation & cavity validation
├── scripts/                   # Setup, GPU testing, runtime auditing & offline NSIS packaging
└── docs/                      # Design specs, setup guides, phase reports & assets
```

---

## Documentation

| Guide | Description |
| --- | --- |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Application architecture and design specification |
| [`docs/SETUP_WINDOWS11.md`](docs/SETUP_WINDOWS11.md) | Windows 11 development and environment setup guide |
| [`docs/MESH_EXPORT.md`](docs/MESH_EXPORT.md) | Multi-view rendering, TSDF fusion, and photometric UV baking pipeline |
| [`docs/TRELLIS.md`](docs/TRELLIS.md) | Microsoft TRELLIS.2 local engine setup, presets, and GPU verification |
| [`docs/VECSHAPE.md`](docs/VECSHAPE.md) | VecShape setup, model files, memory optimizations, and diagnostics |
| [`docs/REDISTRIBUTION.md`](docs/REDISTRIBUTION.md) | Bundled dependency inventory and third-party license review notes |

---

## Licenses & Attribution

- **Budget3D Studio source code**: [MIT License](LICENSE)
- **Third-party code & model weights**: See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) and [`docs/REDISTRIBUTION.md`](docs/REDISTRIBUTION.md)
  - **Budget3D-Idol / Idol-Turbo weights**: Apache-2.0 ([BudgetAny/Budget3D-Idol](https://huggingface.co/BudgetAny/Budget3D-Idol))
  - **VecShape**: Attribution, license, and source revisions are recorded in `backend/vecshape_core/LICENSE`, `NOTICE`, and `__init__.py`
  - **Before releasing compiled binaries or bundled model weights**: Although this source repository is public under MIT, you must comply with upstream licenses for third-party components and weights — notably **ComfyUI** (**GPLv3**), **`comfy-aimdo`** (**GPLv3**), and **DINOv3** (custom license with use restrictions and agreement delivery requirements), as well as FLUX.2 VAE, TRELLIS.2, Pixal3D, Direct3D-V3, Ideogram 4.6 Dev, and UltraTex.
