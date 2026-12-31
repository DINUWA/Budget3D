param([Parameter(Mandatory)][string]$Archive, [Parameter(Mandatory)][string]$Patch)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Zip = "$Root/frontend/node_modules/7zip-bin/win/x64/7za.exe"
$Check = Join-Path (Split-Path -Parent $Patch) "check-$([guid]::NewGuid().ToString('N'))"
$Files = Get-ChildItem -LiteralPath $Patch -Recurse -File
$Names = $Files | ForEach-Object { $_.FullName.Substring($Patch.Length + 1) }
& $Zip x -t7z -bso0 "-o$Check" $Archive @Names 'Budget3D Studio.exe' 'resources/studio/standalone.flag' 'resources/studio/python/python.exe'
if ($LASTEXITCODE) { throw 'Extraction failed' }
foreach ($Name in $Names) {
    if ((Get-FileHash "$Check/$Name").Hash -ne (Get-FileHash "$Patch/$Name").Hash) {
        throw "Incorrect packaged file $Name"
    }
}
foreach ($Name in 'Budget3D Studio.exe','resources/studio/standalone.flag','resources/studio/python/python.exe') {
    if (!(Test-Path -LiteralPath "$Check/$Name" -PathType Leaf)) { throw "Missing $Name" }
}
Push-Location "$Root/frontend"
try {
    node -e "const a=require('@electron/asar'); const v=JSON.parse(a.extractFile(process.argv[1],'package.json')).version; if(v!==require('./package.json').version) throw Error(v); console.log('Studio',v)" "$Check/resources/app.asar"
    if ($LASTEXITCODE) { throw 'Packaged version mismatch' }
} finally { Pop-Location }
Write-Host "Verified $($Names.Count) updated files and standalone runtime entry points."
