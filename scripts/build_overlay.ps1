param([string]$Work, $settings)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Build = "$Work/update-$([guid]::NewGuid().ToString('N'))"
$Patch = "$Build/payload"
$Backend = "$Patch/resources/studio/backend"
$UI = "$Build/ui"
New-Item -ItemType Directory $Backend,$UI | Out-Null
Copy-Item "$Root/backend/*.py" $Backend
& "$PSScriptRoot/stage_vecshape.ps1" -Studio "$Patch/resources/studio"
New-Item -ItemType Directory "$Patch/resources/studio/scripts" | Out-Null
Copy-Item "$PSScriptRoot/gpu_trial.py" "$Patch/resources/studio/scripts"
Push-Location "$Root/frontend"
try {
    npm.cmd run build | Out-Host
    if ($LASTEXITCODE) { throw 'UI build failed' }
    Copy-Item dist,electron,package.json $UI -Recurse
    if ($settings) {
        $json = $settings | Select-Object licenseKey,updateKey,feed,thumbprint,requireLicense | ConvertTo-Json
        [IO.File]::WriteAllText("$UI/electron/publisher.json", $json)
    }
    node node_modules/@electron/asar/bin/asar.js pack $UI "$Patch/resources/app.asar" | Out-Host
    if ($LASTEXITCODE) { throw 'Archive build failed' }
} finally { Pop-Location }
return $Patch
