param([Parameter(Mandatory)][string]$Studio)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
foreach ($Relative in 'backend/vecshape_core', '.runtime-cache/vecshape-deps') {
    $Target = Join-Path $Studio $Relative
    New-Item -ItemType Directory -Force $Target | Out-Null
    Copy-Item "$Root/$Relative/*" -Destination $Target -Recurse -Force -Exclude '__pycache__','*.pyc','.lock','bin'
}
