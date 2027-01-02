param([switch]$RuntimeOnly)

# Budget3D Studio - Windows 11 one-shot setup
# Usage: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Info($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Fail($msg)  { Write-Host "`n[X] $msg" -ForegroundColor Red; exit 1 }

Info "Checking NVIDIA GPU"
try {
  $smi = nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
  Write-Host "    GPU: $smi" -ForegroundColor Green
} catch {
  Fail "nvidia-smi not found. Install the latest NVIDIA driver from https://www.nvidia.com/drivers"
}

Info "Creating third_party directories"
New-Item -ItemType Directory -Force -Path "$Root\third_party", "$Root\outputs", "$Root\uploads" | Out-Null

Info "Cloning Budget3D + idol-sdk"
if (-not (Test-Path "$Root\third_party\Budget3D")) {
  git clone https://github.com/BudgetAny/Budget3D "$Root\third_party\Budget3D"
}
if (-not (Test-Path "$Root\third_party\Budget3D\third_party\idol-sdk")) {
  git clone https://github.com/speridlabs/idol-sdk "$Root\third_party\Budget3D\third_party\idol-sdk"
}
# Budget3D is tested against idol-sdk's initial commit: later commits moved to the
# diffusers >= 0.40 `dtype=` API, which conflicts with the pinned diffusers 0.36.0.
Push-Location "$Root\third_party\Budget3D\third_party\idol-sdk"
git fetch --depth 1 origin 4702a7f00850e34b6e83a2170cc123c3e9570744 2>$null
git checkout 4702a7f0 2>$null
Pop-Location

Info "Creating shared Python virtual environment (backend\.venv-shared)"
Push-Location "$Root\backend"
if (-not (Test-Path ".venv-shared")) { python -m venv .venv-shared }
$Pip = ".\.venv-shared\Scripts\pip.exe"

Info "Installing PyTorch (CUDA 12.8 build) - this is large (~2.8 GB), please wait"
# RTX 50-series (Blackwell) needs CUDA 12.8+; older cards also work with cu128.
& $Pip install torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cu128

Info "Installing shared backend, Idol and mesh-worker requirements"
# idol-sdk's code is imported from the checkout (IDOL_ROOT), NOT as a pip package:
# installing it would upgrade transformers/diffusers against Budget3D's pins.
& $Pip install -r requirements-shared.txt
Pop-Location

if (-not $RuntimeOnly) {
    Info "Downloading Budget3D weights (~1.5 GB each; script avoids the CLI's Windows console encoding bug)"
    $Py = "$Root\backend\.venv-shared\Scripts\python.exe"
    & $Py -X utf8 "$Root\scripts\download_weights.py"

    Info "Converting DINOv3 image encoder (one-time)"
    Push-Location "$Root\third_party\Budget3D"
    & $Py scripts/convert_dinov3_to_hf.py --model-name vith16plus_lvd1689m --save-dir weights/dinov3
    Pop-Location
} else {
    Write-Host 'Skipping model downloads and conversion.'
}

Info "Checking CUDA availability inside the venv"
& $Py -c "import torch; print('CUDA available:', torch.cuda.is_available(), '-', torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')"

Write-Host "`n[OK] Backend setup complete. Next steps:" -ForegroundColor Green
Write-Host "  1. backend\run_dev.bat        (start the Python backend)"
Write-Host "  2. cd frontend; npm install; npm run dev   (start the Electron app)"
Write-Host "`nDone." -ForegroundColor Green
