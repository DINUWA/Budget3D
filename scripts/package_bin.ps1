# Package the Windows offline installer with separate application and model files.
param([string]$Base = "$PSScriptRoot/../releases/phase2")
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -eq 'Desktop') {
    $env:PSModulePath = "$PSHOME\Modules;$env:PSModulePath"
}
$Root = Split-Path -Parent $PSScriptRoot
$Base = (Resolve-Path $Base).Path
$Archive = "$Base/Studio.7z"
$Manifest = "$Base/files.txt"
$Zip = (Resolve-Path "$Root/frontend/node_modules/7zip-bin/win/x64/7za.exe").Path
$Version = (Get-Content -Raw "$Root/frontend/package.json" | ConvertFrom-Json).version
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid release version' }
$Dest = "$Root/releases/v$Version"
if ($Version -ne '1.0.0') { throw 'Update the offline installer version before changing releases.' }
foreach ($Name in 'studio.bin','model.bin','model.bin.partial','Budget3D Studio Setup.exe') {
    if (Test-Path "$Dest/$Name") { throw "Release file already exists at $Dest/$Name" }
}
if ((Get-FileHash $Manifest).Hash -ne '1A005F98698FE74642A980435889306C8642DC1A602F5FC86CD1F1E7EA6730BF') {
    throw 'Expected original Phase 2 files.txt'
}
Write-Host 'Verifying base runtime...'
if ((Get-FileHash $Archive).Hash -ne '73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC') {
    throw 'Expected original Phase 2 runtime'
}
$Patch = & "$PSScriptRoot/build_overlay.ps1" -Work "$Root/releases"
$Work = Split-Path -Parent $Patch
node "$PSScriptRoot/collect_notices.cjs" $Manifest "$Patch/Notices"
if ($LASTEXITCODE) { throw 'License inventory failed' }
& "$PSScriptRoot/stage_offline.ps1" -Patch $Patch -Zip $Zip -Archive $Archive
& $Zip t -t7z "$Work/studio.bin"
if ($LASTEXITCODE) { throw 'Studio integrity check failed' }
& "$PSScriptRoot/check_bin.ps1" -Archive "$Work/studio.bin" -Patch $Patch
& "$Root/backend/.venv-shared/Scripts/python.exe" -B "$PSScriptRoot/package_models.py" "$Work/model.sha256"
if ($LASTEXITCODE) { throw 'Model packaging failed' }
& "$Root/backend/.venv-shared/Scripts/python.exe" -B "$PSScriptRoot/verify_models.py" "$Dest/model.bin" (Get-Content "$Work/model.sha256")
if ($LASTEXITCODE) { throw 'Model integrity check failed' }
& "$PSScriptRoot/finish_offline.ps1" -Work $Work -Dest $Dest -ModelDigest (Get-Content "$Work/model.sha256")
