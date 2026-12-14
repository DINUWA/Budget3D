$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$Comfy = 'third_party/ComfyUI-Ideogram'
$Python = 'backend/.venv-trellis/Scripts/python.exe'
if (!(Test-Path -LiteralPath $Python)) {
    throw 'Set up the CUDA Python runtime with scripts/setup_trellis.ps1 -RuntimeOnly first.'
}
if (!(Test-Path -LiteralPath "$Comfy/main.py")) {
    git clone --depth 1 --branch v0.48.0 https://github.com/Comfy-Org/ComfyUI.git $Comfy
    if ($LASTEXITCODE) { throw 'Cloning ComfyUI for Ideogram failed.' }
}
uv pip install --python $Python --cache-dir .runtime-cache/uv --target "$Comfy/.python-deps" --no-deps comfy-aimdo==0.6.2 comfy-kitchen==0.2.43
if ($LASTEXITCODE) { throw 'Installing Ideogram ComfyUI dependencies failed.' }
& $Python -B -X utf8 backend/ideogram_worker.py --check
if ($LASTEXITCODE) { throw 'Ideogram CUDA runtime check failed.' }
