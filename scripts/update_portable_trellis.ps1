# Refresh the existing portable app; keep backups of the replaced files.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$Resources = Join-Path $Root 'Budget3D Studio\resources'
$Stage = Join-Path $Root '.runtime-cache\portable-app'
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
Copy-Item -LiteralPath frontend/dist -Destination $Stage -Recurse -Force
Copy-Item -LiteralPath frontend/electron -Destination $Stage -Recurse -Force
Copy-Item -LiteralPath frontend/package.json -Destination $Stage -Force
$NewArchive = Join-Path $Root '.runtime-cache\portable-app.asar'
node frontend/node_modules/@electron/asar/bin/asar.js pack $Stage $NewArchive
if ($LASTEXITCODE) { throw 'Packing the app failed' }
$Archive = Join-Path $Resources 'app.asar'
if (-not (Test-Path -LiteralPath "$Archive.before-trellis")) {
    Copy-Item -LiteralPath $Archive -Destination "$Archive.before-trellis"
}
Copy-Item -LiteralPath $NewArchive -Destination $Archive -Force
foreach ($Name in @('app.py', 'pipeline.py', 'trellis.py', 'trellis_worker.py', 'direct3d.py', 'direct3d_helper.py', 'ideogram.py', 'ideogram_worker.py', 'model_manager.py', 'model_transfer.py', 'storage_paths.py')) {
    $Destination = Join-Path $Resources "studio\backend\$Name"
    if ((Test-Path -LiteralPath $Destination) -and -not (Test-Path -LiteralPath "$Destination.before-trellis")) {
        Copy-Item -LiteralPath $Destination -Destination "$Destination.before-trellis"
    }
    Copy-Item -LiteralPath (Join-Path $Root "backend\$Name") -Destination $Destination -Force
}
Write-Host 'Portable app updated. Close and reopen Budget3D Studio.exe.'
