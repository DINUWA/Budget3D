$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$fixture="$PWD\releases\fixture-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory "$fixture\app" | Out-Null
$id=[guid]::NewGuid().ToString('N')
$key="HKCU:\Software\Budget3DStudioTests\$id"
Set-Content "$fixture\app\Budget3D Studio.exe" 'fixture'
Set-Content "$fixture\app\hello.txt" 'fixture'
& ./scripts/package_preview.ps1 $fixture
$target="$fixture\Custom location\Budget3D Studio"
$zip=(Resolve-Path frontend/node_modules/7zip-bin/win/x64/7za.exe).Path
$hash=(Get-FileHash "$fixture\Studio.7z").Hash
$sizeKB = & ./scripts/payload_size.ps1 -Zip $zip -Archive "$fixture/Studio.7z"
if ($sizeKB -ne 65545) { throw "Unexpected size $sizeKB" }
function Build-FixtureInstaller {
    param([string[]]$ExtraFlags)
    & "$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe" /V2 /DTEST "/DTEST_ID=$id" "/DPAYLOAD_KB=$sizeKB" "/DSTAGE=$fixture" "/DZIP=$zip" "/DDIGEST=$hash" @ExtraFlags scripts/preview.nsi
    if($LASTEXITCODE){throw 'compile failed'}
}
Build-FixtureInstaller -ExtraFlags "/DTEST_FREE_KB=$($sizeKB - 1)"
$p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
if($p.ExitCode -ne 11 -or (Test-Path $target)){throw "Space check failed $($p.ExitCode)"}
Write-Host 'insufficient space rejected before extraction'
$overlay="$fixture\overlay"
New-Item -ItemType Directory $overlay | Out-Null
Set-Content "$overlay\updated.txt" 'updated'
$deepName="nested\" + ('x' * 170) + "\header.h"
if(("$target\$deepName").Length -le 260){throw 'Invalid long-path fixture'}
Add-Content "$fixture\files.txt" $deepName -Encoding Unicode
Add-Content "$fixture\files.txt" 'updated.txt' -Encoding Unicode
Build-FixtureInstaller -ExtraFlags "/DSTUDIO_UPDATE=$overlay"
$patchFixture="$fixture\patch"
New-Item -ItemType Directory "$patchFixture\resources" | Out-Null
Set-Content "$patchFixture\resources\app.asar" 'desktop'
Build-FixtureInstaller -ExtraFlags "/DSTUDIO_UPDATE=$patchFixture"
foreach ($expected in 0,24) {
    $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /STUDIOASAR" -Wait -PassThru
    if($p.ExitCode -ne $expected -or (Test-Path $key) -or (Get-Content "$fixture\desktop.next") -ne 'desktop'){
        throw "Unexpected desktop patch result $($p.ExitCode)"
    }
}
Write-Host 'Desktop extraction and overwrite refusal passed'
Build-FixtureInstaller -ExtraFlags "/DSTUDIO_UPDATE=$overlay"
$occupied="$fixture\Existing user folder"
New-Item -ItemType Directory $occupied | Out-Null
Set-Content "$occupied\user.txt" 'retain'
$p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$occupied" -Wait -PassThru
if($p.ExitCode -ne 13 -or (Test-Path "$occupied\.budget3d-preview") -or (Get-Content "$occupied\user.txt") -ne 'retain'){throw 'Occupied destination accepted'}
Write-Host 'occupied destination preserved'
$bytes=[IO.File]::ReadAllBytes("$fixture\Studio.7z")
try {
    Set-Content "$fixture\Studio.7z" 'invalid'
    $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
    if($p.ExitCode -ne 16 -or (Test-Path $target)){throw 'Corrupt payload accepted'}
    Write-Host 'corrupt payload rejected'
} finally { [IO.File]::WriteAllBytes("$fixture\Studio.7z",$bytes) }
$noArchive="$fixture\missing"
New-Item -ItemType Directory $noArchive | Out-Null
Copy-Item "$fixture\Budget3D-Preview.exe" $noArchive
$p=Start-Process "$noArchive\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
if($p.ExitCode -ne 10 -or (Test-Path $target)){throw "Missing archive check failed $($p.ExitCode)"}
Write-Host 'missing archive rejected'
foreach($step in 'install','repair'){
    $destination=if($step -eq 'install'){$target}else{"$fixture\wrong-location"}
    $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$destination" -Wait -PassThru
    if($p.ExitCode -or (Get-Content "$target\updated.txt") -ne 'updated' -or (Get-Content "$target\hello.txt") -ne 'fixture'){throw "$step failed $($p.ExitCode)"}
    Set-Content "$target\hello.txt" 'damaged'
    Set-Content "$target\updated.txt" 'damaged'
    Set-Content "$target\model.txt" 'retain'
    if((Get-ItemPropertyValue $key InstallLocation) -ne $target -or (Test-Path "$fixture\wrong-location")){throw 'Wrong registered path'}
    if($step -eq 'install'){
        $lock=[IO.File]::Open("$target\Budget3D Studio.exe",'Open','Read','None')
        try {
            $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/S /D=$target" -Wait -PassThru
            if($p.ExitCode -ne 14 -or (Get-Content "$target\hello.txt") -ne 'damaged'){throw "Locked repair failed $($p.ExitCode)"}
            $p=Start-Process "$target\Uninstall.exe" -WindowStyle Hidden -ArgumentList "/S _?=$target" -Wait -PassThru
            if($p.ExitCode -ne 14 -or !(Test-Path "$target\hello.txt")){throw "Locked uninstall failed $($p.ExitCode)"}
            Write-Host 'locked repair and uninstall blocked'
        } finally { $lock.Dispose() }
    }
    Write-Host "$step passed"
}
New-Item -ItemType Directory (Split-Path "$target\$deepName") -Force | Out-Null
[IO.File]::WriteAllText("$target\$deepName", 'fixture')
$lock=[IO.File]::Open("$target\hello.txt",'Open','Read','None')
try {
    $p=Start-Process "$target\Uninstall.exe" -WindowStyle Hidden -ArgumentList "/S _?=$target" -Wait -PassThru
    if($p.ExitCode -ne 23 -or !(Test-Path $key) -or !(Test-Path "$target\Uninstall.exe")){
        throw "Partial uninstall failed to preserve recovery options $($p.ExitCode)"
    }
    Write-Host 'partial uninstall retains registration and uninstaller'
} finally { $lock.Dispose() }
$p=Start-Process "$target\Uninstall.exe" -WindowStyle Hidden -ArgumentList "/S _?=$target" -Wait -PassThru
if($p.ExitCode -or (Test-Path "$target\updated.txt") -or (Test-Path "$target\hello.txt") -or !(Test-Path "$target\model.txt")){throw 'uninstall failed'}
if([IO.File]::Exists("$target\$deepName")){throw 'Long path was not removed'}
Write-Host 'long-path removal passed'
if(Test-Path $key){throw 'Test registration remained'}
Write-Host 'uninstall and preservation passed'
$wizard="$fixture\Wizard පරීක්ෂණ\Studio"
Build-FixtureInstaller -ExtraFlags '/DTEST_WIZARD'
foreach($step in 'install','repair'){
    $p=Start-Process "$fixture\Budget3D-Preview.exe" -WindowStyle Hidden -ArgumentList "/D=$fixture\unexpected" -PassThru
    if(!$p.WaitForExit(60000)){
        $p.Kill()
        throw "Wizard $step timed out"
    }
    if($p.ExitCode -or (Test-Path "$fixture\unexpected") -or (Get-ItemPropertyValue $key InstallLocation) -ne $wizard){
        throw "Wizard $step failed $($p.ExitCode)"
    }
    if(@(Get-Content "$fixture\directory-page.txt").Count -ne 1){throw 'Directory page should only appear on first install'}
    if((Get-ItemPropertyValue $key DisplayVersion) -ne '0.1.0 Preview' -or
       (Get-ItemPropertyValue $key EstimatedSize) -ne $sizeKB){throw 'Wrong Apps metadata'}
    if((Get-Content "$wizard\hello.txt") -ne 'fixture'){throw 'Wizard failed to restore file'}
    Set-Content "$wizard\hello.txt" 'damaged'
    Write-Host "Wizard $step passed"
}
$p=Start-Process "$wizard\Uninstall.exe" -WindowStyle Hidden -ArgumentList "/S _?=$wizard" -Wait -PassThru
if($p.ExitCode -or (Test-Path "$wizard\hello.txt") -or (Test-Path $key)){throw 'Wizard cleanup failed'}
Write-Host 'Wizard registration removed'
