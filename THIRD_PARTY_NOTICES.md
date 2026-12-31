# Third-Party Notices & Redistribution Notes

The root [`LICENSE`](LICENSE) (MIT License) applies **only to the original Budget3D Studio source code** authored in this repository. It does **not** grant rights over third-party source code, vendored/bundled components, compiled binaries, Python/CUDA runtimes, or AI model weights.

> **Important before releasing compiled binaries or bundled model weights:**
> Even though this source repository is public under the MIT License, distributing packaged builds (e.g., Windows installers, `studio.bin`, or `model.bin`) triggers additional upstream license obligations. Complete a license compliance review before publishing any binary or weight bundle. See [`docs/REDISTRIBUTION.md`](docs/REDISTRIBUTION.md) for the current Windows preview inventory.

---

## Key Redistribution Requirements to Review

### 1. GPLv3 Components (Copyleft)
- **ComfyUI** — Licensed under **GNU GPLv3**. Bundling ComfyUI or distributing modified ComfyUI builds requires preserving GPLv3 notices, documenting modifications, and complying with GPLv3 sections 4–6 (including providing corresponding source code and build instructions where applicable). Review custom node packs separately (`ComfyUI-GGUF`, `comfyui_ultratex_modular`, `ComfyUI-Direct3D-V3`).
- **`comfy-aimdo` (0.6.0)** — Bundled Python package whose installed `LICENSE` file specifies **GPLv3** (lacked a metadata license label in the preview audit). Review exact obligations and source availability before redistribution.

### 2. Restricted Model Licenses
- **DINOv3** — Governed by the [Meta DINOv3 License](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md), which includes use restrictions and agreement-delivery requirements when redistributing covered materials or converted weights.
- **Ideogram 4.6 Dev & UltraTex / Qwen3 / FLUX.2 weights** — Verify the exact upstream license terms and commercial-use restrictions on every Hugging Face repository and quantized file before bundling or redistributing.

---

## Component & Model License Overview

| Component / Model | License / Terms | Notes & Source |
| --- | --- | --- |
| **Budget3D Studio** (original code) | MIT | Root [`LICENSE`](LICENSE). |
| **Budget3D renderer** (adapted) | MIT | [`docs/BUDGET3D_RENDERER_LICENSE.txt`](docs/BUDGET3D_RENDERER_LICENSE.txt). |
| **VecShape core** (adapted) | MIT | [`backend/vecshape_core/LICENSE`](backend/vecshape_core/LICENSE), [`NOTICE`](backend/vecshape_core/NOTICE), and [`__init__.py`](backend/vecshape_core/__init__.py). |
| **Frontend deps** (React, React DOM, Three.js, Gaussian Splats 3D, etc.) | MIT | Retain notices in packaged builds (`Notices/Frontend-Licenses.txt`). |
| **Electron & Chromium** | MIT / BSD / various | Retain `LICENSE` and `LICENSES.chromium.html` in desktop builds. |
| **ComfyUI** | **GPLv3** | External / optional runtime. See [ComfyUI LICENSE](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE). |
| **`comfy-aimdo` (0.6.0)** | **GPLv3** | Flagged in [`docs/REDISTRIBUTION.md`](docs/REDISTRIBUTION.md) preview audit. |
| **`ComfyUI-Direct3D-V3` wrapper** | MIT (wrapper) | Review native extensions and vendored code separately. |
| **Budget3D-Idol / Idol / Idol-Turbo** | Apache-2.0 | [BudgetAny/Budget3D-Idol](https://huggingface.co/BudgetAny/Budget3D-Idol), [speridlabs/idol](https://huggingface.co/speridlabs/idol), [speridlabs/idol-sdk](https://github.com/speridlabs/idol-sdk). |
| **TRELLIS / TRELLIS.2** | MIT | [microsoft/TRELLIS-image-large](https://huggingface.co/microsoft/TRELLIS-image-large), [microsoft/TRELLIS.2-4B](https://huggingface.co/microsoft/TRELLIS.2-4B). Check encoders/dependencies separately. |
| **Pixal3D** | MIT | [Comfy-Org/Pixal3D](https://huggingface.co/Comfy-Org/Pixal3D). Check quantized files and encoders separately. |
| **Direct3D-V3 INT8** | MIT | [MostAadTech/Direct3D-V3-int8](https://huggingface.co/MostAadTech/Direct3D-V3-int8). |
| **FLUX.2 Klein 4B** | Apache-2.0 | [black-forest-labs/FLUX.2-klein-4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B). Verify exact VAE/weights used. |
| **DINOv3** | **Custom (DINOv3 License)** | [facebookresearch/dinov3 LICENSE](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md). Agreement delivery and use restrictions apply. |
| **DINOv2-Large** | Check upstream card | `facebook/dinov2-large` (used by VecShape; see [`docs/VECSHAPE.md`](docs/VECSHAPE.md)). |
| **Ideogram 4.6 Dev** | Check upstream card | [ideogram-ai/Ideogram-4.6-dev-Comfy](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy). |
| **UltraTex (`flux-2-klein-base-9b-Q4_0`, `Qwen3-8B-Q4_K_M`, LoRAs, decoder, BiRefNet)** | Check upstream cards | Local files listed in `backend/ultratex.py`; not downloaded by the app during inference. |
| **Python, PyTorch, CUDA redistributables & other packages** | Various | Audit via `scripts/audit_runtime.py` and `Notices/Runtime-Index.json` before shipping. |

---

*Note: This document is provided as an engineering reference to track upstream attribution and redistribution checks; it is not legal advice.*
