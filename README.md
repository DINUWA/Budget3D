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
