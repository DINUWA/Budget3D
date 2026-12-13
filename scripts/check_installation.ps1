# Run on a fresh extracted or installed preview without downloading real weights.
param([Parameter(Mandatory)][string]$Installation, [Parameter(Mandatory)][string]$ReportDirectory)
$ErrorActionPreference = 'Stop'
$appRoot = (Get-Item -LiteralPath $Installation).FullName
$output = (New-Item -ItemType Directory -Path $ReportDirectory).FullName
$studio = Join-Path $appRoot 'resources/studio'
$python = Join-Path $studio 'python/python.exe'
foreach ($name in 'Budget3D Studio.exe','resources/app.asar','Notices/Frontend-Licenses.txt') {
    if (!(Test-Path -LiteralPath (Join-Path $appRoot $name) -PathType Leaf)) { throw "Missing $name" }
}
$previousData = $env:BUDGET3D_DATA_DIR
$previousModels = $env:BUDGET3D_MODELS_DIR
Push-Location -LiteralPath $studio
try {
    $env:BUDGET3D_DATA_DIR = Join-Path $output 'පරීක්ෂණ Data'
    $env:BUDGET3D_MODELS_DIR = Join-Path $output 'පරීක්ෂණ Models'
    & $python -I -B "$PSScriptRoot/audit_runtime.py" $appRoot "$output/packages.json"
    if ($LASTEXITCODE) { throw 'Runtime inventory failed.' }
    foreach ($test in 'check_preview.py','check_model_storage.py') {
        & $python -I -B "$PSScriptRoot/$test"
        if ($LASTEXITCODE) { throw "$test failed." }
    }
} finally {
    Pop-Location
    $env:BUDGET3D_DATA_DIR = $previousData
    $env:BUDGET3D_MODELS_DIR = $previousModels
}
