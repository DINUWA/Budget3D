$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$fixture="$PWD\releases\fixture-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory "$fixture\app" | Out-Null
Set-Content "$fixture\app\hello.txt" 'fixture'
& ./scripts/package_preview.ps1 $fixture
$target="$fixture\test-$([guid]::NewGuid().ToString('N'))"
$zip=(Resolve-Path frontend/node_modules/7zip-bin/win/x64/7za.exe).Path
$hash=(Get-FileHash "$fixture\Studio.7z").Hash
& "$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe" /V2 /DTEST "/DSTAGE=$fixture" "/DZIP=$zip" "/DDIGEST=$hash" scripts/preview.nsi
if($LASTEXITCODE){throw 'compile failed'}
$bytes=[IO.File]::ReadAllBytes("$fixture\Studio.7z")
try {
    Set-Content "$fixture\Studio.7z" 'invalid'
    $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
    if(!$p.ExitCode -or (Test-Path $target)){throw 'Corrupt payload accepted'}
    Write-Host 'corrupt payload rejected'
} finally { [IO.File]::WriteAllBytes("$fixture\Studio.7z",$bytes) }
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
