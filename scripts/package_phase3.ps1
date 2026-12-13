# Package a Studio code update over the verified Phase 2 runtime archive.
param([Parameter(Mandatory)][string]$Stage, [switch]$TestInstall, [string]$PublisherConfig)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Stage = (Resolve-Path $Stage).Path
$Zip = (Resolve-Path "$Root/frontend/node_modules/7zip-bin/win/x64/7za.exe").Path
$Compiler = "$env:LOCALAPPDATA\electron-builder\Cache\nsis\nsis-3.0.4.1\makensis.exe"
$Digest = '73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC'
if ((Get-FileHash "$Stage/Studio.7z").Hash -ne $Digest) { throw 'Expected the original Phase 2 runtime archive' }
if ($PublisherConfig) {
    $settings = Get-Content -Raw -LiteralPath $PublisherConfig | ConvertFrom-Json
    if ($settings.requireLicense -isnot [bool]) { throw 'Expected a license policy' }
    foreach ($key in $settings.licenseKey,$settings.updateKey) {
        if ($key -cnotmatch '^-----BEGIN PUBLIC KEY-----\s+[A-Za-z0-9+/=]+\s+-----END PUBLIC KEY-----\s*$') {
            throw 'Only public keys may be bundled'
        }
    }
    $feed = [uri]$settings.feed
    if ($settings.licenseKey -eq $settings.updateKey -or $feed.Scheme -ne 'https' -or
        $feed.UserInfo -or $feed.Query -or $feed.Fragment -or !$feed.Host -or
        $settings.thumbprint -notmatch '^[a-f0-9]{40}$') { throw 'Invalid publisher settings' }
}
$Build = "$Stage/update-$([guid]::NewGuid().ToString('N'))"
$Patch = "$Build/payload"
$Backend = "$Patch/resources/studio/backend"
$UI = "$Build/ui"
New-Item -ItemType Directory $Backend,$UI | Out-Null
Copy-Item "$Root/backend/*.py" $Backend
New-Item -ItemType Directory "$Patch/resources/studio/scripts" | Out-Null
Copy-Item "$PSScriptRoot/gpu_trial.py" "$Patch/resources/studio/scripts"
Push-Location "$Root/frontend"
try {
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'UI build failed' }
    Copy-Item dist,electron,package.json $UI -Recurse
    if ($PublisherConfig) {
        $json = $settings | Select-Object licenseKey,updateKey,feed,thumbprint,requireLicense | ConvertTo-Json
        [IO.File]::WriteAllText("$UI/electron/publisher.json", $json)
    }
    node node_modules/@electron/asar/bin/asar.js pack $UI "$Patch/resources/app.asar"
    if ($LASTEXITCODE) { throw 'Archive build failed' }
} finally { Pop-Location }
$BaseManifest = "$Stage/base-files.txt"
if ((Get-FileHash $BaseManifest).Hash -ne '1A005F98698FE74642A980435889306C8642DC1A602F5FC86CD1F1E7EA6730BF') {
    throw 'Expected the original Phase 2 files.txt as base-files.txt'
}
node "$PSScriptRoot/collect_notices.cjs" $BaseManifest "$Patch/Notices"
if ($LASTEXITCODE) { throw 'License inventory failed' }
$Names = [IO.File]::ReadAllLines($BaseManifest)
$Names += Get-ChildItem $Patch -Recurse -File | ForEach-Object { $_.FullName.Substring($Patch.Length + 1) }
[IO.File]::WriteAllLines("$Stage/files.txt",[string[]]($Names | Sort-Object -Unique),[Text.Encoding]::Unicode)
$SizeKB = & "$PSScriptRoot/payload_size.ps1" -Zip $Zip -Archive "$Stage/Studio.7z" -Overlay $Patch
$Flags = @('/V2',"/DPAYLOAD_KB=$SizeKB","/DSTAGE=$Stage","/DZIP=$Zip","/DDIGEST=$Digest","/DSTUDIO_UPDATE=$Patch")
if ($TestInstall) { $Flags += '/DTEST' }
& $Compiler @Flags "$PSScriptRoot/preview.nsi"
if ($LASTEXITCODE) { throw 'NSIS failed' }
