# Budget3D Studio — App සැලැස්ම (Design Document)

**Image → 3D Model** (3D Gaussian Splat) නිර්මාණය කරන Windows 11 desktop app එකක්.
AI Model: `BudgetAny/Budget3D-Idol` + `BudgetAny/Budget3D-Idol-Turbo` (Hugging Face).

---

## 1. Architecture (සැකිල්ල)

```
┌─────────────────────────────────────────────────────────────┐
│  Electron Shell (Windows 11 desktop app)                     │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  React UI (frontend/)                                  │  │
│  │  • Image drag & drop                                   │  │
│  │  • Quality: Low / Medium / High (auto GPU detect)      │  │
│  │  • Progress bar                                        │  │
│  │  • 3D Viewer (three.js + gaussian-splats-3d)           │  │
│  └───────────────┬───────────────────────────────────────┘  │
└──────────────────┼──────────────────────────────────────────┘
                   │ HTTP (127.0.0.1:8642)
┌──────────────────▼──────────────────────────────────────────┐
│  Python Backend (FastAPI) — backend/                         │
│  • GPU detect (VRAM → preset තෝරයි)                          │
│  • Budget3D pipeline එක අමතයි (subprocess → sample.py)       │
│  • .ply output එක save කරයි / serve කරයි                     │
└──────────────────┼──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│  Budget3D (github.com/BudgetAny/Budget3D) + idol-sdk         │
│  • Budget3D-Idol (50 steps) / Budget3D-Idol-Turbo (5 steps)  │
│  • CUDA GPU (PyTorch) → 3D Gaussians → .ply file             │
└─────────────────────────────────────────────────────────────┘
```

**මේ නිසා මෙහෙම වෙනවා:** UI එක (Electron+React) අලුතෙන් හදනවා, AI කොටස වෙනුවෙන්
අපි Budget3D නිල code එක **subprocess එකක් විදිහට** call කරනවා. Model code
එක copy කරලා වෙනස් කරන්නේ නැති නිසා upstream updates වලටත් හරි.

---

## 2. Quality Settings — Model එක ක්‍රියාත්මක වන විදිහ

App එක පළමු වර open කරන විට GPU VRAM එක **ස්වයංක්‍රීයව** කියවා, පුළුවන්
උපරිම quality level එක තෝරයි. User ට ඕන නම් manually වෙනස් කරන්න පුළුවන්.

| Setting | Model | Steps | Token Budget | VRAM | වේගය (GPU අනුව) | ගුණාත්මකභාවය |
|---------|-------|-------|--------------|------|------------------|----------------|
| **Low**   | Idol-Turbo | 5  | 40% (3,277 tokens)  | ~6.6 GB | වේගවත්ම | සාමාන්‍ය |
| **Medium**| Idol       | 50 | 50% (4,096 tokens)  | ~8.2 GB | මධ්‍යම     | හොඳයි |
| **High**  | Idol       | 50 | 100% (8,192 tokens) | ~9.9 GB | සෙමි     | උපරිම |

Additional options (Advanced panel):
- **Budget slider**: 6.25% – 100% (ඕනෑම අගයක් — එක checkpoint එකෙන් ඕනෑම budget එකක්)
- **Seed**: reproducible results සඳහා
- **`real` mode**: ඡායාරූප (photos) සඳහා Idol crop
- **Fast inference**: bf16 + fused attention + torch.compile (GPU එකට support නම්)

VRAM detection logic (`backend/gpu.py`):
- `torch.cuda.get_device_properties(0).total_memory` වෙතින් VRAM ගණනය
- ≥ 11 GB → High recommended; ≥ 8.5 GB → Medium; ≥ 6.5 GB → Low
- CUDA නැත්නම් → app එක error message එකක් පෙන්වයි (NVIDIA GPU + CUDA අනිවාර්යයි)

---

## 3. User Flow (පරිශීලක ගමන් මාර්ගය)

1. **Home** — Image drag & drop / file picker (JPG, PNG, WEBP)
2. **Settings** — Quality preset (Low/Medium/High) + Advanced (budget, seed, real mode)
3. **Generating** — Progress: `Image preprocessing → Diffusion sampling (steps) → Decoding Gaussians → Done`
   Backend වෙතින් stage-by-stage progress එක poll කරයි
4. **Result** —
   - Interactive 3D viewer එකේ orbit/zoom (three.js gaussian splat renderer)
   - `.ply` එක save/export කරයි (Blender, MeshLab, Windows "3D Viewer" වලින් open කළ හැක)
   - එකම image එකෙන් අඩු budget එකකින් නැවත generate කරන්න re-run බොත්තම

---

## 4. Directory Structure

```
Budget3D/
├── docs/
│   ├── DESIGN.md              ← මේ ලේඛනය
│   └── SETUP_WINDOWS11.md     ← Install guide (Sinhala)
├── scripts/
│   └── setup.ps1              ← එක command එකෙන් setup සම්පූර්ණ කරන script එක
├── backend/                   ← Python FastAPI service
│   ├── requirements.txt
│   ├── app.py                 ← REST API (/generate, /jobs, /gpu …)
│   ├── pipeline.py            ← Budget3D subprocess wrapper
│   ├── gpu.py                 ← VRAM detect + presets
│   └── run_dev.bat
├── frontend/                  ← Electron + React (Vite)
│   ├── package.json
│   ├── electron/main.cjs      ← Electron main process
│   ├── electron/preload.cjs
│   ├── index.html
│   ├── vite.config.mjs
│   └── src/
│       ├── main.jsx
│       ├── App.jsx            ← screen state machine
│       ├── api.js
│       ├── styles.css
│       └── components/
│           ├── DropZone.jsx
│           ├── SettingsPanel.jsx
│           ├── ProgressPanel.jsx
│           └── SplatViewer.jsx
└── README.md
```

---

## 5. API Design (backend ↔ frontend)

| Method | Path | විස්තරය |
|--------|------|---------|
| GET  | `/api/health`          | Backend + CUDA + weights status |
| GET  | `/api/gpu`             | GPU name, VRAM, recommended preset |
| POST | `/api/generate`        | Multipart: image + params → `job_id` දෙයි |
| GET  | `/api/jobs/{id}`       | `{status, stage, progress, error?}` |
| GET  | `/api/results/{id}.ply`| නිම කළ 3D model එක download/view |
| DELETE | `/api/jobs/{id}`     | Job එක cancel/remove |

Job state machine: `queued → preprocessing → sampling → decoding → done | error`

---

## 6. Windows 11 සඳහා අවශ්‍ය දේවල්

| අවශ්‍යයි | Version | Notes |
|---------|---------|-------|
| Windows 11 | x64 | — |
| NVIDIA GPU | ≥ 6.5 GB VRAM | CUDA 12.x support (RTX 30/40/50 ආදී) |
| NVIDIA Driver | නවතම | GPU එකෙන් ස්වයංක්‍රීය ලැබේ |
| Python | 3.10 – 3.13 | ⚠️ 3.14 තාක්ෂණිකව නවමු නිසා pinned deps install වෙන්නේ නැත; 3.12/3.13 භාවිතා කරන්න |
| Node.js | 20 LTS+ | `winget install OpenJS.NodeJS.LTS` |
| Git | ඕනෑම | `winget install Git.Git` |
| PyTorch | CUDA build | `pip install torch --index-url .../cu124` |
| CUDA Toolkit | අවශ්‍ය නැත (runtime driver එකෙන්) | නමුත් `torch.compile` සඳහා recommended |
| Disk space | ~15 GB | weights 1.5 GB + encoders + venv |

**වැදගත්:** DINOv3 ViT-H+/16 සහ FLUX.2 VAE යන encoders ස්වයංක්‍රීයව download වේ
(පළමු run එකේදී). ඒවාට තමන්ගේම licenses තිබේ.

---

## 7. Packaging (Distribution)

- **Dev mode**: `npm run dev` → Vite dev server + Electron window + Python backend
- **Production**: `npm run dist` → electron-builder එකෙන් `.exe` installer එකක්
  - Backend Python env එක app එක සමඟ bundle කිරීමට: `PyInstaller` එකෙන් `backend.exe` හදා
    Electron resources folder එකට දානවා
  - Weights (1.5 GB) පළමු launch එකේදී download කිරීමට "Download model" screen එකක්
    (storage ඉතුරු කරන්න) — හෝ installer එකට ඇතුළත් කිරීම විකල්පයක්

---

## 8. License Notes

- Budget3D code: MIT · Weights: Apache-2.0
- DINOv3 (Meta) සහ FLUX.2 VAE (Black Forest Labs) — වෙනම licenses; commercial
  භාවිතයට පෙර ඒවා පරීක්ෂා කරන්න
