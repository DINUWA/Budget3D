param([Parameter(Mandatory)][string]$Work,[Parameter(Mandatory)][string]$Dest,
      [Parameter(Mandatory)][string]$ModelDigest)
$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
$Zip="$Root\frontend\node_modules\7zip-bin\win\x64\7za.exe"
$NSIS="$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe"
$Work=(Resolve-Path -LiteralPath $Work).Path
$Dest=(Resolve-Path -LiteralPath $Dest).Path
if ($ModelDigest -notmatch '^[a-f0-9]{64}$') {throw 'Expected model SHA-256'}
$App="$Work\studio.bin"
$Models="$Dest\model.bin"
& "$Root/backend/.venv-shared/Scripts/python.exe" -B "$PSScriptRoot/offline_manifest.py" $Zip $App $Models $Work
if($LASTEXITCODE){throw 'Offline manifest failed'}
& "$Root/backend/.venv-shared/Scripts/python.exe" -B "$PSScriptRoot/check_offline_models.py" $Work $Models
if($LASTEXITCODE){throw 'Model discovery check failed'}
$Sizes=Get-Content -Raw "$Work/sizes.json" | ConvertFrom-Json
$Digest=(Get-FileHash -LiteralPath $App).Hash
Write-Host "studio.bin $Digest"
Write-Host "model.bin $ModelDigest"
& $NSIS /V2 "/DPAYLOAD_KB=$($Sizes.studio)" "/DMODEL_KB=$($Sizes.models)" "/DSTAGE=$Work" "/DZIP=$Zip" "/DDIGEST=$Digest" "/DMODEL_DIGEST=$ModelDigest" "$PSScriptRoot/offline.nsi"
if($LASTEXITCODE){throw 'Offline installer build failed'}
$Setup='Budget3D Studio Setup.exe'
if((Get-Item "$Work\$Setup").VersionInfo.ProductVersion -ne '1.0.0'){throw 'Incorrect Setup version'}
Move-Item -LiteralPath $App -Destination "$Dest\studio.bin"
Move-Item -LiteralPath "$Work\$Setup" -Destination "$Dest\$Setup"
Get-ChildItem -LiteralPath $Dest | Format-Table Name,Length
