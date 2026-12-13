param([Parameter(Mandatory)][string]$Stage)
$ErrorActionPreference = 'Stop'
$Stage = (Resolve-Path $Stage).Path
$Zip = (Resolve-Path "$PSScriptRoot\..\frontend\node_modules\7zip-bin\win\x64\7za.exe").Path
$Compiler = "$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe"
$Archive = "$Stage\Studio.7z"
if (Test-Path $Archive) { throw 'Use a fresh staging directory' }
Push-Location "$Stage\app"
try {
    $Manifest = Join-Path $Stage 'files.txt'
    $Root = (Get-Location).Path
    $Files = [IO.Directory]::EnumerateFiles($Root,'*','AllDirectories')
    $Names = foreach($Path in $Files) {
        if($Path -match '\.(safetensors|ckpt|pt)$'){throw "Unexpected model $Path"}
        $Path.Substring($Root.Length + 1)
    }
    [IO.File]::WriteAllLines($Manifest,[string[]]$Names,[Text.Encoding]::Unicode)
    & $Zip a -t7z -mx=1 -mmt=8 -bso0 $Archive '.\*'
    if ($LASTEXITCODE) { throw 'Packaging failed' }
    & $Zip t -bso0 $Archive
    if ($LASTEXITCODE) { throw 'Archive check failed' }
} finally { Pop-Location }
$Digest = (Get-FileHash $Archive -Algorithm SHA256).Hash
$SizeKB = & "$PSScriptRoot/payload_size.ps1" -Zip $Zip -Archive $Archive
& $Compiler /V2 "/DPAYLOAD_KB=$SizeKB" "/DSTAGE=$Stage" "/DZIP=$Zip" "/DDIGEST=$Digest" "$PSScriptRoot\preview.nsi"
if ($LASTEXITCODE) { throw 'NSIS failed' }
Write-Host "Keep $Stage\Budget3D-Preview.exe and Studio.7z together."
