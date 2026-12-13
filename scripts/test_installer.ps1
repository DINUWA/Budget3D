$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$fixture="$PWD\releases\fixture-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory "$fixture\app" | Out-Null
Set-Content "$fixture\app\hello.txt" 'fixture'
& ./scripts/package_preview.ps1 $fixture
$target="$fixture\Custom location\Budget3D Studio"
$zip=(Resolve-Path frontend/node_modules/7zip-bin/win/x64/7za.exe).Path
$hash=(Get-FileHash "$fixture\Studio.7z").Hash
$sizeKB = & ./scripts/payload_size.ps1 -Zip $zip -Archive "$fixture/Studio.7z"
if ($sizeKB -ne 65541) { throw "Unexpected size $sizeKB" }
function Build-FixtureInstaller {
    param([string[]]$ExtraFlags)
    & "$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe" /V2 /DTEST "/DPAYLOAD_KB=$sizeKB" "/DSTAGE=$fixture" "/DZIP=$zip" "/DDIGEST=$hash" @ExtraFlags scripts/preview.nsi
    if($LASTEXITCODE){throw 'compile failed'}
}
Build-FixtureInstaller -ExtraFlags "/DTEST_FREE_KB=$($sizeKB - 1)"
$p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
if(!$p.ExitCode -or (Test-Path $target)){throw 'Insufficient space accepted'}
Write-Host 'insufficient space rejected before extraction'
Build-FixtureInstaller
$occupied="$fixture\Existing user folder"
New-Item -ItemType Directory $occupied | Out-Null
Set-Content "$occupied\user.txt" 'retain'
$p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$occupied" -Wait -PassThru
if(!$p.ExitCode -or (Test-Path "$occupied\.budget3d-preview") -or (Get-Content "$occupied\user.txt") -ne 'retain'){throw 'Occupied destination accepted'}
Write-Host 'occupied destination preserved'
$bytes=[IO.File]::ReadAllBytes("$fixture\Studio.7z")
try {
    Set-Content "$fixture\Studio.7z" 'invalid'
    $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
    if(!$p.ExitCode -or (Test-Path $target)){throw 'Corrupt payload accepted'}
    Write-Host 'corrupt payload rejected'
} finally { [IO.File]::WriteAllBytes("$fixture\Studio.7z",$bytes) }
New-Item -ItemType Directory $target | Out-Null
foreach($step in 'install','repair'){
$p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
if($p.ExitCode -or (Get-Content "$target\hello.txt") -ne 'fixture'){throw "$step failed $($p.ExitCode)"}
Set-Content "$target\hello.txt" 'damaged'
Set-Content "$target\model.txt" 'retain'
Write-Host "$step passed"
}
$p=Start-Process "$target\Uninstall.exe" -WindowStyle Hidden -ArgumentList "/S _?=$target" -Wait -PassThru
if($p.ExitCode -or (Test-Path "$target\hello.txt") -or !(Test-Path "$target\model.txt")){throw 'uninstall failed'}
Write-Host 'uninstall and preservation passed'
