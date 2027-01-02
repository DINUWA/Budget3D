# Windows 11 Setup Guide (සිංහල)

Budget3D Studio app එක Windows 11 වල ක්‍රියාත්මක කරන ආකාරය.

---

## Step 1 — අවශ්‍ය Software එක install කරන්න

PowerShell (Admin) එකේ මේවා run කරන්න:

```powershell
winget install Git.Git
winget install Python.Python.3.12   # ⚠️ 3.13/3.12 භාවිතා කරන්න - 3.14 නෙමෙයි (torch pinned deps)
winget install OpenJS.NodeJS.LTS
```

ඊට පස්සේ PowerShell එක close කරලා අලුතෙන් open කරන්න (PATH update වෙන්න).

**NVIDIA GPU check කරන්න:**

```powershell
nvidia-smi
```

- මේක වැඩ කරනවා නම් GPU එක හරි. `Driver Version` අවම 550+ වෙන්න ඕන.
- VRAM 6.5 GB ට වඩා තියෙනවද බලන්න (Low setting එකට අවම).
- `nvidia-smi` වැඩ නොකරනවා නම්: NVIDIA driver එක <https://www.nvidia.com/drivers> වෙතින් install කරන්න.

---

## Step 2 — එක command එකෙන් setup කරන්න

```powershell
cd D:\MyProject\Budget3D
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

මේ script එක කරන දේවල්:

1. Budget3D GitHub repo එක clone කරයි (`third_party/Budget3D`)
2. idol-sdk clone කරයි (`third_party/idol-sdk`)
3. සියලුම engines සඳහා පොදු Python virtual environment එකක් හදයි (`backend/.venv-shared`)
4. PyTorch CUDA build + requirements install කරයි
5. Budget3D-Idol / Idol-Turbo weights download කරයි (Hugging Face වෙතින්, ~1.5 GB each)
6. DINOv3 encoder එක convert කරයි (එක වරක් පමණයි)

⚠️ සම්පූර්ණ download එක ~15 GB පමා වේ. Wi-Fi නම් ටික වෙලා යයි.

---

## Step 3 — App එක run කරන්න

Terminal එකක **backend** එක start කරන්න:

```powershell
cd D:\MyProject\Budget3D\backend
run_dev.bat
```

අනෙක් Terminal එකක **frontend** එක (Electron window එක open වේ):

```powershell
cd D:\MyProject\Budget3D\frontend
npm install
npm run dev
```

---

## Step 4 — Image එකකින් 3D Model එකක් හදන්න

1. App window එකට image එක drag & drop කරන්න
2. Quality එක තෝරන්න: **Low / Medium / High**
   (GPU VRAM එක අනුව recommended එක ස්වයංක්‍රීයව පෙන්වයි)
3. **Generate** ඔබන්න → progress bar එක wait කරන්න
4. 3D preview එක බලන්න (rotate / zoom) → **Save .ply** ඔබලා file එක export කරන්න

### Best results වලට උපදෙස්
- Background එක සියුම්/එක වර්ණ (solid) වන object photos භාවිතා කරන්න
- Object එක frame එකේ මැදට ආවේණික විය යුතුයි
- ඡායාරූප සඳහා **Advanced → Real mode** ඔබන්න
- වේගවත් previews වලට Low (Turbo), final quality වලට High භාවිතා කරන්න

---

## Step 5 — Self-contained .exe installer හදන්න (විකල්පයයි)

```powershell
cd D:\MyProject\Budget3D
powershell -ExecutionPolicy Bypass -File scripts\build_dist.ps1
```

මෙම script එක:
1. `backend/backend.exe` — PyInstaller frozen Python backend
2. React UI — Vite production build
3. NSIS installer — `frontend/release/Budget3D Studio Setup 0.1.0.exe`

Installer size: **~300–500 MB** (AI weights bundle නොවේ).

> ⚠️ **AI weights (~3 GB)** installer සමඟ separately distribute කරන්න:
> `third_party\Budget3D\weights\` folder එක installer ට ළඟින් `weights\` folder ලෙස.

---

## පොදු ගැටලු (Troubleshooting)

| ගැටලුව | විසඳුම |
|--------|---------|
| `CUDA not available` | PyTorch CUDA build එක install වුණේ නැත: `pip install torch --index-url https://download.pytorch.org/whl/cu124` |
| `CUDA out of memory` | Quality එක **Low** එකට දාන්න, budget එක අඩු කරන්න, වෙනත් GPU-heavy apps close කරන්න |
| `torch.compile` fail | Advanced එකේ "Fast inference" එක off කරන්න (Windows මත Triton issues සාමාන්‍යයි) |
| Weights download fail | `huggingface-cli download BudgetAny/Budget3D-Idol ...` අතින් run කරන්න |
| Electron window එක white | Backend එක run වෙනවද බලන්න (`http://127.0.0.1:8642/api/health` browser එකේ open කරලා) |

## Preparing a runtime without model weights

For staging, run each setup script with its existing developer prerequisites.

```powershell
.\scripts\setup.ps1 -RuntimeOnly
.\scripts\setup_trellis.ps1 -RuntimeOnly
```

These commands still download code and dependencies and run runtime checks.
They skip checkpoint downloads, DINOv3 conversion and TRELLIS weight preparation.
Without the switch, setup retains its original model preparation steps.
The installer still needs to package the runtimes. On a clean machine Budget3D
also needs the converted DINOv3 encoder and FLUX.2 VAE before offline inference.
