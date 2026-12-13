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
    '44186B5D78C72B39D98A8D0E353DA86A9733C2F5085BC0D78EC03CFE5D2F5636') {
    throw 'Expected the original Phase 8 final-build files.txt'
}
$dir = (Get-Item -LiteralPath $Overlay).FullName.TrimEnd('\')
$checks = [ordered]@{}
foreach ($file in Get-ChildItem -LiteralPath $dir -File -Recurse) {
    $checks[$file.FullName.Substring($dir.Length+1)] = (Get-FileHash -LiteralPath $file.FullName).Hash
}
$folder = [IO.Directory]::CreateDirectory($Destination).FullName
$stage = Join-Path $folder ([guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $stage
$index = Join-Path $stage 'phase8_overlay.json'
$checks | ConvertTo-Json | Set-Content -LiteralPath $index -Encoding utf8NoBOM
if ((Get-FileHash -LiteralPath $index).Hash -ne
    '8A5A8A8A890121D3E019E0B5602561AD89FF06B475C8164E28D79F3FC446A25E') {
    throw 'Expected the Phase 8 overlay on Windows'
}
Copy-Item -LiteralPath $list.FullName -Destination "$stage\files.txt"
Copy-Item -LiteralPath "$PSScriptRoot\windows_acceptance.ps1","$PSScriptRoot\windows_inventory.ps1","$PSScriptRoot\..\docs\PHASE9.md" -Destination $stage
$zip = Join-Path $folder 'Budget3D-Windows-Test.zip'
Compress-Archive -Path "$stage\*" -DestinationPath $zip
Get-FileHash -LiteralPath $zip
