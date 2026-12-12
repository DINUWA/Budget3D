param([Parameter(Mandatory)][string]$Stage)
$ErrorActionPreference = 'Stop'
$Stage = (Resolve-Path $Stage).Path
$Zip = (Resolve-Path "$PSScriptRoot\..\frontend\node_modules\7zip-bin\win\x64\7za.exe").Path
$Compiler = "$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe"
$Archive = "$Stage\Studio.7z"
if (Test-Path $Archive) { throw 'Use a fresh staging directory' }
Push-Location "$Stage\app"
try {
    & $Zip a -t7z -mx=1 -mmt=4 -bso0 $Archive '.\*'
    if ($LASTEXITCODE) { throw 'Packaging failed' }
    & $Zip t -bso0 $Archive
    if ($LASTEXITCODE) { throw 'Archive check failed' }
} finally { Pop-Location }
$Digest = (Get-FileHash $Archive -Algorithm SHA256).Hash
& $Compiler /V2 "/DSTAGE=$Stage" "/DZIP=$Zip" "/DDIGEST=$Digest" "$PSScriptRoot\preview.nsi"
if ($LASTEXITCODE) { throw 'NSIS failed' }
Write-Host "Keep $Stage\Budget3D-Preview.exe and Studio.7z together."
