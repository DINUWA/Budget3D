$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
$Dir="$Root\releases\offline-test-$([guid]::NewGuid().ToString('N'))"
$Zip="$Root\frontend\node_modules\7zip-bin\win\x64\7za.exe"
$NSIS="$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe"
$App="$Dir\Installed Studio"
New-Item -ItemType Directory -Path $Dir | Out-Null
Push-Location $Dir
try {
    Set-Content 'Budget3D Studio.exe' 'fixture'
    Set-Content 'model.test' 'model'
    Set-Content files.txt 'Budget3D Studio.exe' -Encoding Unicode
    & $Zip a -t7z -bso0 studio.bin 'Budget3D Studio.exe'
    if($LASTEXITCODE){throw 'fixture failed'}
    & $Zip a -tzip -bso0 model.bin model.test
    if($LASTEXITCODE){throw 'model fixture failed'}
    $argsNSIS=@('/V2','/DTEST','/DPAYLOAD_KB=1024','/DMODEL_KB=1024',"/DSTAGE=$Dir","/DZIP=$Zip","/DDIGEST=$((Get-FileHash studio.bin).Hash)","/DMODEL_DIGEST=$((Get-FileHash model.bin).Hash)")
    function Invoke-SetupCheck([int]$Expected,[string]$Folder=$App){
        $p=Start-Process "$Dir\Budget3D Studio Setup.exe" -WindowStyle Hidden -ArgumentList "/S /D=$Folder" -Wait -PassThru
        if($p.ExitCode -ne $Expected){throw "Expected $Expected, got $($p.ExitCode)"}
        Write-Host "Passed exit $Expected"
    }
    & $NSIS @argsNSIS /DTEST_FREE_KB=1500 "$PSScriptRoot\offline.nsi"
    if($LASTEXITCODE){throw 'compile failed'}
    Invoke-SetupCheck 11
    Rename-Item model.bin model.save
    Invoke-SetupCheck 0 "$Dir\App only"
    if(!(Test-Path "$Dir\App only\Budget3D Studio.exe") -or (Test-Path "$Dir\App only\resources\studio\models")){throw 'App only failed'}
    & $NSIS @argsNSIS "$PSScriptRoot\offline.nsi"
    if($LASTEXITCODE){throw 'compile failed'}
    Rename-Item studio.bin studio.save
    Invoke-SetupCheck 10
    Set-Content studio.bin 'damaged'
    Invoke-SetupCheck 16
    Move-Item studio.save studio.bin -Force
    Set-Content model.bin 'damaged'
    Invoke-SetupCheck 26
    if(Test-Path "$App\Budget3D Studio.exe"){throw 'Modified target before validation'}
    Move-Item model.save model.bin -Force
    Invoke-SetupCheck 0
    $Model="$App\resources\studio\models\model.test"
    if((Get-Content $Model) -ne 'model'){throw 'Missing model'}
    Set-Content $Model 'damaged'
    Set-Content "$App\personal.txt" 'retain'
    Invoke-SetupCheck 0
    if((Get-Content $Model) -ne 'model' -or (Get-Content "$App\personal.txt") -ne 'retain'){throw 'Repair failed'}
    $p=Start-Process "$App\Uninstall.exe" -WindowStyle Hidden -ArgumentList "/S _?=$App" -Wait -PassThru
    if($p.ExitCode -or (Test-Path "$App\Budget3D Studio.exe") -or !(Test-Path $Model) -or !(Test-Path "$App\personal.txt")){throw 'Uninstall failed'}
    Write-Host 'Offline installer tests passed'
} finally {Pop-Location}
