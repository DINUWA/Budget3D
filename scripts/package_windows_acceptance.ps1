#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Manifest,
    [Parameter(Mandatory)][string]$Overlay,
    [Parameter(Mandatory)][string]$Destination
)
$ErrorActionPreference = 'Stop'
$list = Get-Item -LiteralPath $Manifest
if ((Get-FileHash -LiteralPath $list.FullName).Hash -ne
    'BCB54E4AF7B1BDC3D96569D6E0E73FAD2E260027ECCE3910D0824D406D56F5AA') {
    throw 'Expected the original Phase 13 final-build files.txt'
}
$dir = (Get-Item -LiteralPath $Overlay).FullName.TrimEnd('\')
$checks = [ordered]@{}
foreach ($file in Get-ChildItem -LiteralPath $dir -File -Recurse) {
    $checks[$file.FullName.Substring($dir.Length+1)] = (Get-FileHash -LiteralPath $file.FullName).Hash
}
$folder = [IO.Directory]::CreateDirectory($Destination).FullName
$stage = Join-Path $folder ([guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $stage
$index = Join-Path $stage 'phase13_overlay.json'
$checks | ConvertTo-Json | Set-Content -LiteralPath $index -Encoding utf8NoBOM
if ((Get-FileHash -LiteralPath $index).Hash -ne
    'A2E16F93F369D30C7691D636918BC1DD86DB85C27DCCE86D4649AE04AC65B323') {
    throw 'Expected the Phase 13 overlay on Windows'
}
Copy-Item -LiteralPath $list.FullName -Destination "$stage\files.txt"
Copy-Item -LiteralPath "$PSScriptRoot\windows_acceptance.ps1","$PSScriptRoot\windows_inventory.ps1","$PSScriptRoot\..\docs\PHASE14.md" -Destination $stage
foreach ($tool in 'windows_gpu_trial.ps1','review_gpu_trials.py','gpu_trial.py','review_preview.py') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $tool) -Destination $stage
}
$zip = Join-Path $folder 'Budget3D-Phase13-Windows-Test.zip'
Compress-Archive -Path "$stage\*" -DestinationPath $zip
Get-FileHash -LiteralPath $zip
