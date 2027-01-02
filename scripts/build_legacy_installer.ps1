# Budget3D Studio — Self-contained .exe build script
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\build_dist.ps1
#
# Output: frontend\release\Budget3D Studio Setup 0.1.0.exe

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root     = Split-Path $PSScriptRoot -Parent
$Backend  = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Venv     = Join-Path $Backend ".venv-shared"
$Python   = Join-Path $Venv "Scripts\python.exe"
$PyInst   = Join-Path $Venv "Scripts\pyinstaller.exe"

Write-Host ""
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "  Budget3D Studio — Distribution Build" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host ""

# ── 0. Prerequisite checks ────────────────────────────────────────────────────
Write-Host "[0/4] Prerequisites check..." -ForegroundColor Yellow

if (-not (Test-Path $Python)) {
    Write-Error "Python venv not found at $Venv. Run scripts\setup.ps1 first."
}
if (-not (Test-Path $PyInst)) {
    Write-Host "  Installing PyInstaller..." -ForegroundColor DarkYellow
    & $Python -m pip install pyinstaller --quiet
}

$NodeOk = Get-Command node -ErrorAction SilentlyContinue
if (-not $NodeOk) { Write-Error "Node.js not found. Install from https://nodejs.org" }

Write-Host "  OK" -ForegroundColor Green

# ── 1. Build backend.exe via PyInstaller ─────────────────────────────────────
Write-Host ""
Write-Host "[1/4] Building backend.exe (PyInstaller)..." -ForegroundColor Yellow

$SpecFile  = Join-Path $Backend "backend.spec"
$BackendDist = Join-Path $Backend "dist\backend"

# Clean previous build to avoid stale artefacts
if (Test-Path (Join-Path $Backend "dist"))  { Remove-Item (Join-Path $Backend "dist")  -Recurse -Force }
if (Test-Path (Join-Path $Backend "build")) { Remove-Item (Join-Path $Backend "build") -Recurse -Force }

Push-Location $Backend
try {
    & $PyInst $SpecFile `
        --distpath "$Backend\dist" `
        --workpath "$Backend\build" `
        --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit $LASTEXITCODE)" }
} finally { Pop-Location }

$BackendExe = Join-Path $BackendDist "backend.exe"
if (-not (Test-Path $BackendExe)) {
    Write-Error "backend.exe not produced. Check PyInstaller output above."
}
Write-Host "  backend.exe built: $BackendExe" -ForegroundColor Green

# ── 2. Install npm dependencies ───────────────────────────────────────────────
Write-Host ""
Write-Host "[2/4] Installing npm dependencies..." -ForegroundColor Yellow
Push-Location $Frontend
try {
    npm install --prefer-offline
    if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
} finally { Pop-Location }
Write-Host "  OK" -ForegroundColor Green

# ── 3. Vite production build ──────────────────────────────────────────────────
Write-Host ""
Write-Host "[3/4] Building React frontend (Vite)..." -ForegroundColor Yellow
Push-Location $Frontend
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "vite build failed" }
} finally { Pop-Location }
Write-Host "  OK" -ForegroundColor Green

# ── 4. electron-builder → NSIS installer ─────────────────────────────────────
Write-Host ""
Write-Host "[4/4] Packaging with electron-builder (NSIS installer)..." -ForegroundColor Yellow

# Check for icon — create a placeholder if missing (electron-builder needs it)
$IconDir  = Join-Path $Root "docs\assets"
$IconFile = Join-Path $IconDir "icon.ico"
if (-not (Test-Path $IconFile)) {
    Write-Host "  No icon.ico found — build will use electron default icon." -ForegroundColor DarkYellow
    # Remove icon refs so electron-builder doesn't error
    $PkgJson = Join-Path $Frontend "package.json"
    $pkg = Get-Content $PkgJson -Raw | ConvertFrom-Json
    $pkg.build.win.PSObject.Properties.Remove("icon")
    $pkg.build.nsis.PSObject.Properties.Remove("installerHeaderIcon")
    $pkg | ConvertTo-Json -Depth 10 | Set-Content $PkgJson -Encoding UTF8
    Write-Host "  Removed icon references from package.json for this build." -ForegroundColor DarkYellow
}

Push-Location $Frontend
try {
    npx electron-builder --win --x64
    if ($LASTEXITCODE -ne 0) { throw "electron-builder failed" }
} finally { Pop-Location }

# ── Done ─────────────────────────────────────────────────────────────────────
$ReleaseDir = Join-Path $Frontend "release"
$Installer  = Get-ChildItem $ReleaseDir -Filter "*.exe" | Where-Object { $_.Name -notlike "*.blockmap" } | Select-Object -First 1

$PkgJson = Join-Path $Frontend "package.json"
$PkgMeta = Get-Content $PkgJson -Raw | ConvertFrom-Json
$Version = $PkgMeta.version
$ZipOutDir = Join-Path $Root "releases\v$Version"
$ZipPath = $null
if ($Installer) {
    New-Item -ItemType Directory -Force -Path $ZipOutDir | Out-Null
    $ZipPath = Join-Path $ZipOutDir "Budget3D-Studio-Setup-v$Version.zip"
    if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
    Compress-Archive -Path $Installer.FullName -DestinationPath $ZipPath -CompressionLevel Optimal
}

Write-Host ""
Write-Host "=========================================" -ForegroundColor Green
Write-Host "  BUILD COMPLETE!" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Green
if ($Installer) {
    Write-Host "  Installer: $($Installer.FullName)" -ForegroundColor White
    $SizeMB = [math]::Round($Installer.Length / 1MB, 1)
    Write-Host "  Size:      $SizeMB MB" -ForegroundColor White
    if ($ZipPath) {
        $ZipSizeMB = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
        Write-Host "  Zip:       $ZipPath ($ZipSizeMB MB)" -ForegroundColor White
    }
} else {
    Write-Host "  Installer in: $ReleaseDir" -ForegroundColor White
}
Write-Host ""
Write-Host "NOTE: AI weights (~3 GB) are NOT bundled." -ForegroundColor Yellow
Write-Host "      Copy third_party\Budget3D\weights\ to distribute with installer." -ForegroundColor Yellow
Write-Host ""
