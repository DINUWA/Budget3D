param([switch]$RuntimeOnly)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$Uv = (Get-Command uv -ErrorAction Stop).Source
$TrellisPython = Join-Path $Root 'backend\.venv-trellis\Scripts\python.exe'
$Cache = Join-Path $Root '.runtime-cache\uv'
if (-not (Test-Path -LiteralPath 'third_party\ComfyUI\main.py')) {
    git clone https://github.com/Comfy-Org/ComfyUI.git third_party/ComfyUI
    if ($LASTEXITCODE) { throw 'ComfyUI checkout failed' }
    git -C third_party/ComfyUI checkout e9afbccc2669677076feb08e52658f129cd8c12b
    if ($LASTEXITCODE) { throw 'Checking out the tested ComfyUI revision failed' }
}
if (-not (Test-Path -LiteralPath $TrellisPython)) {
    & $Uv --cache-dir $Cache venv --python backend/.venv/Scripts/python.exe backend/.venv-trellis
    if ($LASTEXITCODE) { throw 'Creating TRELLIS environment failed' }
}
& $Uv pip install --python $TrellisPython --cache-dir $Cache torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cu128
if ($LASTEXITCODE) { throw 'Installing CUDA PyTorch failed' }
& $Uv pip install --python $TrellisPython --cache-dir $Cache -r backend/requirements-trellis.txt
if ($LASTEXITCODE) { throw 'Installing TRELLIS dependencies failed' }
& $Uv pip install --python $TrellisPython --target "$Root/.runtime-cache/vecshape-deps" --no-deps --only-binary :all: scikit-image==0.26.0 lazy-loader==0.6 imageio==2.38.2 tifffile==2026.12.12
if ($LASTEXITCODE) { throw 'VecShape geometry dependency setup failed' }
if (-not $RuntimeOnly) {
    & $TrellisPython -u scripts/prepare_trellis.py
    if ($LASTEXITCODE) { throw 'Preparing TRELLIS weights failed' }
} else {
    Write-Host 'Skipping model downloads and conversion.'
}

& $TrellisPython -u backend/trellis_worker.py --check
if ($LASTEXITCODE) { throw 'TRELLIS runtime check failed' }
$Revision = git -C third_party/ComfyUI rev-parse HEAD
@{ comfy_commit = $Revision; torch = '2.9.1+cu128' } | ConvertTo-Json | Set-Content -LiteralPath backend/.trellis-ready.json -Encoding utf8
Write-Host 'TRELLIS runtime is ready. Restart the app/backend to refresh its status.'
