# ⚡ Budget3D Studio

**එක image එකකින් 3D model එකක්** — Windows 11 desktop app.
AI: [BudgetAny/Budget3D-Idol](https://huggingface.co/BudgetAny/Budget3D-Idol) (+ Turbo)

## විශේෂාංග
- 🖼️ Image drag & drop → 🧊 interactive 3D Gaussian splat preview
- ⚙️ **Quality presets (Low / Medium / High)** — GPU VRAM එක ස්වයංක්‍රීයව detect වී ගැළපෙන setting එක තෝරයි:

  | Setting | Model | Token budget | VRAM |
  |---------|-------|--------------|------|
  | Low   | Idol-Turbo (5 steps) | 40% | ~6.6 GB |
  | Medium| Idol (50 steps)      | 50% | ~8.2 GB |
  | High  | Idol (50 steps)      | 100%| ~9.9 GB |

- 🎛️ Advanced: custom token budget (6.25%–100%), seed, `real` photo mode, fast inference
- 💾 Export: **.ply** (Gaussian splats), **textured .glb**, **OBJ + MTL + PNG (.zip)** — Multi-View Rendering + TSDF Fusion + Photometric UV Baking, quality/texture settings සහ cancel කළ හැකි progress සමඟ.

## ඉක්මන් ආරම්භය

### Windows x64 offline setup 1.0.0

එකම folder එකේ `Budget3D Studio Setup.exe`, `studio.bin` සහ `model.bin` තබා Setup විවෘත කරන්න. Models සමඟ install කරන්න අවම වශයෙන් 110 GiB හිස් ඉඩ ඇති drive එකක කෙටි path එකක් තෝරන්න. Setup එක SHA-256 පරීක්ෂා කර app එක සහ models දෙකම offline install කරයි. වෙනම extract කරන්න අවශ්‍ය නැහැ.

`studio.bin` අනිවාර්යයි. `model.bin` නැතිනම් app එක පමණක් install කළ හැක. පසුව ගොනු තුනම එකට තබා Setup නැවත ධාවනය කිරීමෙන් models එකතු කළ හැක. Repair කිරීමේදී package එකේ නමින්ම තිබෙන model ගොනු නැවත ලියැවේ. Uninstall කළත් models සහ ඔබගේ outputs ඉතිරි වේ.

Models install වෙන්නේ `resources/studio/models` තුළයි. කලින් වෙනත් model folder එකක් තෝරා ඇත්නම් Settings තුළ Default වෙත මාරු කර app එක නැවත ආරම්භ කරන්න. GPU drivers වෙනම අවශ්‍යයි.

Build එක සඳහා මුල් `releases/phase2/Studio.7z` සහ `files.txt`, local weights, portable Hugging Face model cache, Ideogram runtime, UltraTex ComfyUI සහ එහි `python_embeded`, backend virtual environment සහ NSIS අවශ්‍යයි. `scripts/package_models.py` හි model ගොනු ලැයිස්තුව ඇත. UltraTex setup එක වෙනත් තැනක නම් `BUDGET3D_ULTRATEX_COMFY` සකසන්න. `frontend` folder එකේ `npm run dist` ධාවනය කරන්න. ප්‍රතිඵලය `releases/v1.0.0/` යටතේ ලැබේ. පවතින release එක overwrite නොකෙරේ.

### Development

```powershell
# 1. සම්පූර්ණ setup (එක වරක් පමණයි — විස්තර: docs\SETUP_WINDOWS11.md)
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

# 2. Backend start (Terminal A)
backend\run_dev.bat

# 3. App window එක (Terminal B)
cd frontend
npm install
npm run dev
```

## Local Image Gen

Ideogram 4.6 Dev weights `models/ideogram` ෆෝල්ඩරයේ තබා, CUDA runtime එක සකස් කළ පසු `scripts/setup_ideogram.ps1` ධාවනය කරන්න. App එකේ **Image Gen** tab එකෙන් PNG images සාදා Asset Library එකට එකතු කළ හැක. **3D Mesh Refine → Generate Grey Clay from Color** එකෙන් ලැබෙන image එක Grey Clay input එකට එක් වේ.

[Ideogram 4.6 Dev model files and license](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy)

## ලේඛන
- 📐 App සැලැස්ම: [`docs/DESIGN.md`](docs/DESIGN.md)
- 🪟 Windows 11 install guide: [`docs/SETUP_WINDOWS11.md`](docs/SETUP_WINDOWS11.md)
- 🧊 Textured mesh export: [`docs/MESH_EXPORT.md`](docs/MESH_EXPORT.md)
- Microsoft TRELLIS.2 local engine: [`docs/TRELLIS.md`](docs/TRELLIS.md)

## Licenses
Budget3D code: MIT · Weights: Apache-2.0 · DINOv3 / FLUX.2 VAE: තමන්ගේම licenses (commercial භාවිතයට පෙර පරීක්ෂා කරන්න)

### Texture Generation with UltraTex

Open **Texture**, drop a GLB and a front reference (PNG, JPEG or WebP), then choose **Generate Texture**. Studio uses the first frame of an animated reference. It uses the alpha channel for cutouts and BiRefNet for opaque images. The six-view GGUF workflow generates base color, roughness and metallic textures and bakes them into a GLB in the asset library. Start with 2048 px and 4 steps. Set a seed to repeat the sampling settings.

Studio starts a private local ComfyUI worker per job. It uses the existing E:/ComfyUI-Easy-Install/ComfyUI-Easy-Install/ComfyUI installation by default. To use another installation, set BUDGET3D_ULTRATEX_COMFY to the folder containing main.py and BUDGET3D_ULTRATEX_PYTHON to its Python executable before starting Studio. The installation needs the ComfyUI-GGUF and comfyui_ultratex_modular node packs, CUDA and the local models listed in backend/ultratex.py. The app does not download the weights.
